//! Release selection is repeated at install time. The UI can constrain the result, never supply URLs.
use super::*;

// 1.x is the integrated distribution. Tags imported from either upstream
// must never become upgrade or rollback candidates.
pub(super) fn stable(tag: &str) -> Option<SemVer> {
    let version = parse_semver(tag)?;
    (version.major == 1
        && u16::try_from(version.minor).is_ok()
        && u16::try_from(version.patch).is_ok()
        && tag == format!("v{}.{}.{}", version.major, version.minor, version.patch))
    .then_some(version)
}

fn rollback_version(tag: &str, current: &SemVer) -> Result<SemVer> {
    let version = stable(tag).context("Choose a stable integrated release such as v1.0.0")?;
    ensure!(
        &version < current,
        "Choose an older integrated VODKA release"
    );
    Ok(version)
}

// Never report "up to date" if the signed index is unavailable or stale.
fn resolve<T>(select: impl FnOnce(Vec<UpdateInfo>) -> Result<T>) -> Result<T> {
    mirror::fetch()
        .and_then(select)
        .map_err(|error| anyhow!("Update check failed (Tencent Cloud: {error})"))
}

fn newest(releases: Vec<UpdateInfo>) -> Result<UpdateInfo> {
    let info = releases
        .into_iter()
        .next()
        .context("invalid signed index")?;
    ensure!(
        !is_newer(&info.latest_version, CURRENT_VERSION),
        "index behind installed version"
    );
    Ok(info)
}

pub(super) fn latest() -> Result<UpdateInfo> {
    resolve(newest)
}

fn exact(releases: Vec<UpdateInfo>, tag: &str) -> Result<UpdateInfo> {
    releases
        .into_iter()
        .find(|info| Some(info.latest_version.as_str()) == tag.strip_prefix('v'))
        .context("version missing")
}

pub(super) fn rollback(tag: &str) -> Result<UpdateInfo> {
    let current = parse_semver(CURRENT_VERSION).context("Invalid launcher version")?;
    rollback_version(tag, &current)?;
    resolve(|releases| exact(releases, tag))
}

pub fn previous_releases() -> Result<Vec<UpdateInfo>> {
    resolve(|releases| {
        Ok(releases
            .into_iter()
            .filter(|info| is_newer(&info.latest_version, CURRENT_VERSION))
            .collect())
    })
}

// The checksum authenticates the ZIP against the release metadata. Check the
// actual payload as well to catch mislabelled or mixed release artifacts.
pub(super) fn build_stamp(exe: &[u8]) -> Result<&[u8]> {
    ensure!(exe.starts_with(b"MZ"), "Not a VODKA executable");
    let mut stamp = None;
    for (offset, _) in exe.iter().enumerate().filter(|(_, b)| **b == b'V') {
        let Some(id) = exe[offset..]
            .strip_prefix(b"VODKA-BUILD-ID:")
            .and_then(|tail| tail.get(..28))
        else {
            continue;
        };
        if id[..12].iter().all(u8::is_ascii_hexdigit)
            && id[12] == b'-'
            && id[13..27].iter().all(u8::is_ascii_digit)
            && id[27] == b';'
        {
            ensure!(
                stamp.is_none_or(|prev| prev == id),
                "Conflicting VODKA build IDs"
            );
            stamp = Some(id);
        }
    }
    stamp.context("Missing VODKA build ID")
}

// A suffix alone does not prove this is a self-update artifact. The runner
// also carries a build ID, so require the launcher's config filename as well.
pub(super) fn launcher_backup(bytes: &[u8]) -> bool {
    const CONFIG: &[u8] = b"launcher-config.json";
    build_stamp(bytes).is_ok() && bytes.windows(CONFIG.len()).any(|word| word == CONFIG)
}

pub(super) fn verify_pair(tag: &str, core: &[u8], launcher: &[u8]) -> Result<()> {
    let version = stable(tag).context("Invalid integrated release version")?;
    ensure!(
        build_stamp(core)? == build_stamp(launcher)?,
        "Launcher and runner builds do not match"
    );
    // Tauri writes both file and product versions in VS_FIXEDFILEINFO.
    // Include its resource key and padding to avoid matching a stray DWORD.
    let ms =
        u32::from(u16::try_from(version.major)?) << 16 | u32::from(u16::try_from(version.minor)?);
    let ls = u32::from(u16::try_from(version.patch)?) << 16;
    let fixed: Vec<u8> = [0xfeef04bd, 0x10000, ms, ls, ms, ls]
        .into_iter()
        .flat_map(u32::to_le_bytes)
        .collect();
    let key = b"V\0S\0_\0V\0E\0R\0S\0I\0O\0N\0_\0I\0N\0F\0O\0\0\0\0\0";
    ensure!(
        launcher.iter().enumerate().any(|(i, byte)| *byte == 0xbd
            && launcher[..i].ends_with(key)
            && launcher[i..].starts_with(&fixed)),
        "Downloaded launcher does not report version {tag}"
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(version: &str) -> UpdateInfo {
        UpdateInfo {
            current_version: CURRENT_VERSION.into(),
            latest_version: version.into(),
            update_available: is_newer(CURRENT_VERSION, version),
            release_name: String::new(),
            notes: String::new(),
            asset_size: Some(42),
            source: "Tencent Cloud",
            signed_sha256: "ab".repeat(32),
        }
    }

    #[test]
    fn an_empty_or_lagging_index_cannot_claim_the_launcher_is_up_to_date() {
        assert!(
            !newest(vec![fixture(CURRENT_VERSION)])
                .unwrap()
                .update_available
        );
        assert!(newest(vec![fixture("1.65535.1")]).unwrap().update_available);
        assert!(newest(vec![fixture("1.0.0")]).is_err());
        assert!(newest(vec![]).is_err());
    }

    #[test]
    fn rollback_only_selects_the_requested_version() {
        let older = exact(vec![fixture("1.0.2"), fixture("1.0.0")], "v1.0.0").unwrap();
        assert_eq!(older.latest_version, "1.0.0");
        assert!(exact(vec![fixture("1.0.2")], "v1.0.0").is_err());
    }

    #[test]
    fn approval_pins_version_size_and_signed_digest() {
        for (tag, rollback) in [("v1.65535.1", false), ("v1.0.0", true)] {
            let mut fresh = fixture(&tag[1..]);
            let wire = serde_json::to_value(&fresh).unwrap();
            assert_eq!(wire["signedSha256"], "ab".repeat(32));
            let mut approval = serde_json::json!({
                "tag": tag, "rollback": rollback, "assetSize": 42, "signedSha256": null,
            });
            assert!(serde_json::from_value::<UpdateApproval>(approval.clone()).is_err());
            approval["signedSha256"] = wire["signedSha256"].clone();
            let approval: UpdateApproval = serde_json::from_value(approval).unwrap();
            approval.verify(&fresh).unwrap();
            let mut changed = fresh.clone();
            changed.latest_version = "1.0.2".into();
            assert!(approval.verify(&changed).is_err());
            changed = fresh.clone();
            changed.asset_size = Some(43);
            assert!(approval.verify(&changed).is_err());
            fresh.signed_sha256 = "cd".repeat(32);
            assert!(approval.verify(&fresh).is_err());
        }
    }

    #[test]
    fn accepts_only_canonical_paired_older_versions() {
        let first = parse_semver("1.0.0").unwrap();
        for tag in [
            "1.0.0",
            "v1.0",
            "v01.0.0",
            "V1.0.0",
            "v1.0.0 ",
            "v1.0.0/../",
            "v1.0.0+local",
            "v1.0.1-beta",
            "v0.7.1",
            "v0.99.99",
            "v2.0.0",
            "v1.65536.0",
        ] {
            assert!(stable(tag).is_none(), "{tag}");
        }
        assert!(rollback_version("v1.0.0", &first).is_err());
        assert!(rollback_version("v1.0.1", &first).is_err());
        assert!(rollback_version("v1.0.0", &parse_semver("1.0.1").unwrap()).is_ok());
    }

    #[test]
    fn launcher_must_match_tag_and_core_stamp() {
        let core = b"MZ...VODKA-BUILD-ID:123456789abc-20261212000000;";
        let mut exe = core.to_vec();
        for c in "VS_VERSION_INFO\0\0".encode_utf16() {
            exe.extend(c.to_le_bytes());
        }
        for word in [0xfeef04bdu32, 0x10000, 0x10000, 0, 0x10000, 0] {
            exe.extend(word.to_le_bytes());
        }
        verify_pair("v1.0.0", core, &exe).unwrap();
        assert!(verify_pair("v1.0.1", core, &exe).is_err());
        exe[20] = b'f';
        assert!(verify_pair("v1.0.0", core, &exe).is_err());
        assert!(build_stamp(b"MZ...VODKA-BUILD-ID:dev;").is_err());
    }

    #[test]
    #[ignore = "Live read-only request to the integrated release repository"]
    fn integrated_history_tags_are_usable() {
        if let Some(first) = previous_releases().unwrap().first() {
            let exact = rollback(&format!("v{}", first.latest_version)).unwrap();
            assert_eq!(first.signed_sha256, exact.signed_sha256);
            assert_eq!(first.asset_size, exact.asset_size);
        }
    }
}

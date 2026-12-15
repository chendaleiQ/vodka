//! Release selection is repeated at install time. The UI can constrain the result, never supply URLs.
use super::*;
use serde::de::DeserializeOwned;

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

pub(super) fn response_text(response: reqwest::blocking::Response, limit: u64) -> Result<String> {
    ensure!(
        allowed_github_url(response.url().as_str()),
        "Unexpected release host"
    );
    let mut text = String::new();
    response.take(limit + 1).read_to_string(&mut text)?;
    ensure!(
        text.len() as u64 <= limit,
        "Release response exceeds size limit"
    );
    Ok(text)
}

fn fetch<T: DeserializeOwned>(suffix: &str) -> Result<T> {
    let client = http_client(Duration::from_secs(20))?;
    let request = client
        .get(format!(
            "https://api.github.com/repos/{REPO}/releases{suffix}"
        ))
        .header("Accept", "application/vnd.github+json")
        .header("X-GitHub-Api-Version", "2022-11-28");
    let response = request.send().context("Checking GitHub for releases")?;
    ensure!(
        response.status().is_success(),
        "GitHub returned HTTP {}",
        response.status()
    );
    serde_json::from_str(&response_text(response, 8 * 1024 * 1024)?)
        .context("Parsing GitHub release metadata")
}

fn info(release: GitHubRelease, requested: Option<&str>) -> Result<UpdateInfo> {
    let tag = release.tag_name.as_str();
    ensure!(
        !release.draft && !release.prerelease && stable(tag).is_some(),
        "Expected a stable release"
    );
    if let Some(expected) = requested {
        ensure!(
            tag == expected,
            "Requested {expected}, but GitHub returned {tag}"
        );
    }
    let page = format!("https://github.com/{REPO}/releases");
    let release_url = format!("{page}/tag/{tag}");
    ensure!(release.html_url == release_url, "Unexpected release page");
    let asset = |name: &str| -> Result<&GitHubAsset> {
        let mut matches = release
            .assets
            .iter()
            .filter(|a| a.name.eq_ignore_ascii_case(name));
        let file = matches
            .next()
            .with_context(|| format!("{tag} is missing {name}"))?;
        ensure!(
            matches.next().is_none() && file.name == name,
            "Ambiguous release asset {name}"
        );
        ensure!(
            file.browser_download_url == format!("{page}/download/{tag}/{name}"),
            "Unexpected {name} URL for {tag}"
        );
        Ok(file)
    };
    let zip = asset(ASSET_NAME)?;
    let sums = asset(CHECKSUMS_NAME)?;
    ensure!(
        (1..=MAX_RELEASE_ZIP).contains(&zip.size) && (1..=65536).contains(&sums.size),
        "Invalid release asset size"
    );
    let latest_version = tag[1..].to_owned();
    Ok(UpdateInfo {
        current_version: CURRENT_VERSION.to_owned(),
        update_available: is_newer(CURRENT_VERSION, &latest_version),
        latest_version,
        release_name: release
            .name
            .filter(|n| !n.trim().is_empty())
            .unwrap_or_else(|| tag.to_owned()),
        release_url,
        notes: release.body.unwrap_or_default(),
        asset_url: Some(zip.browser_download_url.clone()),
        asset_size: Some(zip.size),
        checksums_url: Some(sums.browser_download_url.clone()),
        source: "GitHub".to_owned(),
        signed_sha256: None,
    })
}

fn resolve(
    index: Result<Vec<UpdateInfo>>,
    requested: Option<&str>,
    github: impl FnOnce() -> Result<UpdateInfo>,
) -> Result<UpdateInfo> {
    let selected = index.ok().and_then(|releases| match requested {
        Some(tag) => releases
            .into_iter()
            .find(|info| Some(info.latest_version.as_str()) == tag.strip_prefix('v')),
        None => releases
            .into_iter()
            .next()
            .filter(|info| !is_newer(&info.latest_version, CURRENT_VERSION)),
    });
    selected.map_or_else(github, Ok)
}

pub(super) fn latest() -> Result<UpdateInfo> {
    resolve(mirror::fetch(), None, || info(fetch("/latest")?, None))
}

pub(super) fn rollback(tag: &str) -> Result<UpdateInfo> {
    let current = parse_semver(CURRENT_VERSION).context("Invalid launcher version")?;
    rollback_version(tag, &current)?;
    resolve(mirror::fetch(), Some(tag), || {
        info(fetch(&format!("/tags/{tag}"))?, Some(tag))
    })
}

fn eligible(current: &SemVer, releases: Vec<GitHubRelease>) -> Vec<UpdateInfo> {
    let mut versions = std::collections::BTreeMap::new();
    for release in releases {
        if let Ok(version) = rollback_version(&release.tag_name, current)
            && let Ok(info) = info(release, None)
        {
            versions.entry(version).or_insert(info);
        }
    }
    versions.into_values().rev().collect()
}

pub fn previous_releases() -> Result<Vec<UpdateInfo>> {
    let current = parse_semver(CURRENT_VERSION).context("Invalid launcher version")?;
    if let Ok(releases) = mirror::fetch() {
        return Ok(releases
            .into_iter()
            .filter(|info| is_newer(&info.latest_version, CURRENT_VERSION))
            .collect());
    }
    Ok(eligible(&current, fetch("?per_page=100")?))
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

    fn fixture(tag: &str) -> GitHubRelease {
        GitHubRelease {
            tag_name: tag.into(),
            name: None,
            body: None,
            html_url: format!("https://github.com/{REPO}/releases/tag/{tag}"),
            draft: false,
            prerelease: false,
            assets: [ASSET_NAME, CHECKSUMS_NAME]
                .map(|name| GitHubAsset {
                    name: name.into(),
                    size: 42,
                    browser_download_url: format!(
                        "https://github.com/{REPO}/releases/download/{tag}/{name}"
                    ),
                })
                .into(),
        }
    }

    #[test]
    fn lookup_prefers_the_index_and_falls_back_on_errors_or_missing_tags() {
        let index = vec![
            info(fixture("v1.65535.1"), None).unwrap(),
            info(fixture("v1.0.0"), None).unwrap(),
        ];
        let unexpected = || panic!("unexpected GitHub request");
        let latest = resolve(Ok(index.clone()), None, unexpected).unwrap();
        assert_eq!(latest.latest_version, "1.65535.1");
        let old = resolve(Ok(index.clone()), Some("v1.0.0"), unexpected).unwrap();
        assert_eq!(old.latest_version, "1.0.0");
        let github = || info(fixture("v1.0.1"), None);
        assert_eq!(
            resolve(Ok(index), Some("v1.0.1"), github)
                .unwrap()
                .latest_version,
            "1.0.1"
        );
        assert_eq!(
            resolve(Err(anyhow!("offline")), None, github)
                .unwrap()
                .latest_version,
            "1.0.1"
        );
    }

    #[test]
    fn approval_pins_version_size_and_signed_digest_for_updates_and_rollbacks() {
        for (tag, rollback) in [("v1.65535.1", false), ("v1.0.0", true)] {
            let mut fresh = info(fixture(tag), None).unwrap();
            let mut approval: UpdateApproval = serde_json::from_value(serde_json::json!({
                "tag": tag, "rollback": rollback, "assetSize": 42, "signedSha256": null,
            }))
            .unwrap();
            approval.verify(&fresh).unwrap(); // GitHub at both check and install.
            fresh.signed_sha256 = Some("ab".repeat(32));
            let wire = serde_json::to_value(&fresh).unwrap();
            assert_eq!(wire["signedSha256"], "ab".repeat(32));
            approval.signed_sha256 = fresh.signed_sha256.clone();
            approval.verify(&fresh).unwrap();
            let mut changed = fresh.clone();
            changed.latest_version = "1.0.2".into();
            assert!(approval.verify(&changed).is_err());
            changed = fresh.clone();
            changed.asset_size = Some(43);
            assert!(approval.verify(&changed).is_err());
            fresh.signed_sha256 = Some("cd".repeat(32));
            assert!(approval.verify(&fresh).is_err());
            fresh.signed_sha256 = None; // Recheck fell back to unsigned metadata.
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
            assert!(info(fixture(tag), None).is_err(), "{tag}");
        }
        assert!(rollback_version("v1.0.0", &first).is_err());
        assert!(rollback_version("v1.0.1", &first).is_err());
        assert!(rollback_version("v1.0.0", &parse_semver("1.0.1").unwrap()).is_ok());
    }

    #[test]
    fn history_excludes_incomplete_drafts_and_duplicates_and_sorts_numerically() {
        let mut input: Vec<_> = [
            "v1.0.2", "v1.0.10", "v1.0.2", "v0.7.1", "v1.0.1", "v1.0.3", "v1.0.4", "v1.0.5",
            "v1.1.0",
        ]
        .map(fixture)
        .into();
        input[4].draft = true;
        input[5].prerelease = true;
        input[6].assets.pop();
        input[7].assets.remove(0);
        assert_eq!(
            eligible(&parse_semver("1.1.0").unwrap(), input)
                .into_iter()
                .map(|i| i.latest_version)
                .collect::<Vec<_>>(),
            ["1.0.10", "1.0.2"]
        );
    }

    #[test]
    fn only_the_forks_exact_release_page_and_assets_are_accepted() {
        let tag = "v1.0.0";
        assert!(info(fixture(tag), Some(tag)).is_ok());
        assert!(info(fixture(tag), Some("v1.0.1")).is_err());
        let mut bad = fixture(tag);
        bad.html_url = bad.html_url.replace(REPO, "skuza-oss/vodka");
        assert!(info(bad, Some(tag)).is_err());
        for index in [0, 1] {
            let mut bad = fixture(tag);
            let url = &mut bad.assets[index].browser_download_url;
            *url = url.replace(REPO, "skuza-oss/vodka");
            assert!(info(bad, Some(tag)).is_err());
        }
        let mut dup = fixture(tag);
        dup.assets.push(fixture(tag).assets.remove(0));
        assert!(info(dup, Some(tag)).is_err());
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
    fn missing_or_null_title_and_notes_use_the_release_tag() {
        for nullable in [false, true] {
            let mut json = serde_json::json!({
                "tag_name":"v1.0.0", "draft":false, "prerelease":false,
                "html_url":fixture("v1.0.0").html_url
            });
            if nullable {
                json["name"] = serde_json::Value::Null;
                json["body"] = serde_json::Value::Null;
            }
            let mut release: GitHubRelease = serde_json::from_value(json).unwrap();
            release.assets = fixture("v1.0.0").assets;
            let result = info(release, None).unwrap();
            assert_eq!(result.release_name, "v1.0.0");
            assert_eq!(result.notes, "");
        }
    }

    #[test]
    #[ignore = "Live read-only request to the integrated release repository"]
    fn integrated_history_tags_are_usable() {
        if let Some(first) = previous_releases().unwrap().first() {
            let exact = rollback(&format!("v{}", first.latest_version)).unwrap();
            assert_eq!(first.asset_url, exact.asset_url);
            assert_eq!(first.checksums_url, exact.checksums_url);
            assert_eq!(first.asset_size, exact.asset_size);
        }
    }
}

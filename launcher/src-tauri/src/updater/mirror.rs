//! Only the launcher chooses URLs. The mirror signs the exact UTF-8 payload,
//! including the version and the digest and size of each archive.
use super::*;
use ring::signature::{ED25519, UnparsedPublicKey};

const ROOT: &str = "https://codex-reset.opentunnel.asia/vodka-updates";
const PUBLIC_KEY: &str = "33b138476fce9fad82cbae1f60e84d80ad5858e796d9e9c4881ef760e8302f13";
const MAX_INDEX: u64 = 8 * 1024 * 1024;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Envelope {
    payload: String,
    signature: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Index {
    schema: u32,
    releases: Vec<Release>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Release {
    tag: String,
    name: String,
    notes: String,
    size: u64,
    sha256: String,
    setup_size: u64,
    setup_sha256: String,
    sums_sha256: String,
}

fn lower_hex(value: &str, bytes: usize) -> bool {
    value.len() == bytes * 2
        && value
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn verify(text: &str, key: &[u8]) -> Result<Vec<UpdateInfo>> {
    let envelope: Envelope = serde_json::from_str(text)?;
    ensure!(
        lower_hex(&envelope.signature, 64),
        "Invalid signature encoding"
    );
    UnparsedPublicKey::new(&ED25519, key)
        .verify(
            envelope.payload.as_bytes(),
            &hex::decode(envelope.signature)?,
        )
        .map_err(|_| anyhow!("Invalid update index signature"))?;

    let index: Index = serde_json::from_str(&envelope.payload)?;
    ensure!(
        index.schema == 1 && (1..=100).contains(&index.releases.len()),
        "Invalid update index"
    );
    let mut previous = None;
    let mut releases = Vec::with_capacity(index.releases.len());
    for release in index.releases {
        let tag = release.tag;
        let version = history::stable(&tag).context("Expected a stable release")?;
        ensure!(
            previous.as_ref().is_none_or(|prev| prev > &version),
            "Invalid release order"
        );
        previous = Some(version);
        ensure!(
            (1..=MAX_RELEASE_ZIP).contains(&release.size)
                && (1..=MAX_RELEASE_ZIP).contains(&release.setup_size)
                && lower_hex(&release.sha256, 32)
                && lower_hex(&release.setup_sha256, 32)
                && lower_hex(&release.sums_sha256, 32),
            "Invalid release metadata"
        );
        releases.push(UpdateInfo {
            current_version: CURRENT_VERSION.into(),
            latest_version: tag[1..].into(),
            update_available: is_newer(CURRENT_VERSION, &tag),
            release_name: if release.name.trim().is_empty() {
                tag.clone()
            } else {
                release.name
            },
            release_url: format!("https://github.com/{REPO}/releases/tag/{tag}"),
            notes: release.notes,
            asset_url: Some(format!("{ROOT}/{tag}/{ASSET_NAME}")),
            asset_size: Some(release.size),
            checksums_url: Some(format!("{ROOT}/{tag}/{CHECKSUMS_NAME}")),
            source: "Tencent Cloud".into(),
            signed_sha256: Some(release.sha256),
        });
    }
    Ok(releases)
}

pub(super) fn fetch() -> Result<Vec<UpdateInfo>> {
    let url = format!("{ROOT}/index.json");
    let response = http_client(Duration::from_secs(6))?
        .get(&url)
        .header(reqwest::header::CACHE_CONTROL, "no-cache")
        .send()?;
    ensure!(
        response.status() == reqwest::StatusCode::OK && response.url().as_str() == url,
        "Unexpected update index response"
    );
    let mut text = String::new();
    response.take(MAX_INDEX + 1).read_to_string(&mut text)?;
    ensure!(
        text.len() as u64 <= MAX_INDEX,
        "Release response exceeds size limit"
    );
    verify(&text, &hex::decode(PUBLIC_KEY)?)
}

// Retry only the same archive. GitHub checksums must never replace a signed digest.
pub(super) fn download<T>(
    info: &UpdateInfo,
    mut attempt: impl FnMut(&str, &str) -> Result<T>,
) -> Result<T> {
    let tag = format!("v{}", info.latest_version);
    let url = format!("{ROOT}/{tag}/{ASSET_NAME}");
    ensure!(
        history::stable(&tag).is_some() && info.asset_url.as_ref() == Some(&url),
        "Unexpected mirror asset"
    );
    let hash = info
        .signed_sha256
        .as_deref()
        .context("Missing signed digest")?;
    attempt(&url, hash).or_else(|_| {
        attempt(
            &format!("https://github.com/{REPO}/releases/download/{tag}/{ASSET_NAME}"),
            hash,
        )
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use ring::signature::{Ed25519KeyPair, KeyPair};
    use serde_json::{Value, json};

    fn release(tag: &str) -> Value {
        json!({
            "tag": tag, "name": "更新", "notes": "测试\n说明",
            "size": 3, "sha256": hex::encode(Sha256::digest(b"abc")),
            "setup_size": 10, "setup_sha256": "ef".repeat(32), "sums_sha256": "09".repeat(32)
        })
    }

    fn signed(releases: Value) -> (Value, Vec<u8>) {
        let key = Ed25519KeyPair::from_seed_unchecked(&[42; 32]).unwrap();
        let payload =
            serde_json::to_string_pretty(&json!({"schema":1, "releases":releases})).unwrap();
        let signature = hex::encode(key.sign(payload.as_bytes()));
        (
            json!({"payload": payload, "signature":signature}),
            key.public_key().as_ref().to_vec(),
        )
    }

    #[test]
    fn signature_covers_original_utf8_bytes_and_requires_the_pinned_key() {
        let (mut index, key) = signed(json!([release("v1.0.10"), release("v1.0.2")]));
        let raw = index.to_string();
        let releases = verify(&raw, &key).unwrap();
        assert_eq!(releases[0].source, "Tencent Cloud");
        assert_eq!(releases[0].latest_version, "1.0.10");
        assert_eq!(releases[1].notes, "测试\n说明");
        assert_eq!(
            releases[1].release_url,
            format!("https://github.com/{REPO}/releases/tag/v1.0.2")
        );
        assert!(verify(&raw, &hex::decode(PUBLIC_KEY).unwrap()).is_err());
        assert!(verify(&raw.replace("更新", "更改"), &key).is_err());
        let mut altered = index.clone();
        altered["payload"] = json!(format!("{} ", index["payload"].as_str().unwrap()));
        assert!(verify(&altered.to_string(), &key).is_err());
        let signature = index["signature"].as_str().unwrap().to_owned();
        for invalid in [
            signature.to_uppercase(),
            signature[2..].into(),
            "00".repeat(64),
        ] {
            index["signature"] = json!(invalid);
            assert!(verify(&index.to_string(), &key).is_err());
        }
    }

    #[test]
    fn even_signed_metadata_must_be_canonical_ordered_and_bounded() {
        let valid = release("v1.0.3");
        for list in [
            json!([]),
            json!([valid, valid]),
            json!([valid, release("v1.0.4")]),
            json!([release("v1.0.2/../v1.0.3")]),
            json!([release("v1.0.2-beta")]),
            json!([release("v2.0.0")]),
        ] {
            let (index, key) = signed(list);
            assert!(verify(&index.to_string(), &key).is_err());
        }
        for (field, value) in [
            ("sha256", json!("AA".repeat(32))),
            ("sha256", json!("01".repeat(31))),
            ("setup_sha256", json!("zz".repeat(32))),
            ("sums_sha256", json!(null)),
            ("size", json!(0)),
            ("size", json!(MAX_RELEASE_ZIP + 1)),
            ("setup_size", json!(MAX_RELEASE_ZIP + 1)),
            ("asset_url", json!("https://example.org/arbitrary.zip")),
        ] {
            let mut invalid = release("v1.0.1");
            invalid[field] = value;
            let (index, key) = signed(json!([valid, invalid]));
            assert!(verify(&index.to_string(), &key).is_err(), "{field}");
        }
    }

    #[test]
    fn fallback_keeps_signed_size_and_hash_and_retries_only_the_same_tag() {
        let (index, key) = signed(json!([release("v1.0.2")]));
        let mut info = verify(&index.to_string(), &key).unwrap().remove(0);
        let dir = tempfile::tempdir().unwrap();
        let read = |data: &[u8], hash: &str| receive_zip(data, dir.path(), 3, hash, |_| {});
        let mut urls = vec![];
        let file = download(&info, |url, hash| {
            urls.push(url.to_owned());
            read(if urls.len() == 1 { b"bad" } else { b"abc" }, hash)
        })
        .unwrap();
        assert_eq!(fs::read(file.path()).unwrap(), b"abc");
        assert_eq!(
            urls,
            [
                format!("{ROOT}/v1.0.2/{ASSET_NAME}"),
                format!("https://github.com/{REPO}/releases/download/v1.0.2/{ASSET_NAME}")
            ]
        );
        for bytes in [b"ab".as_slice(), b"abcd", b"bad"] {
            assert!(download(&info, |_, hash| read(bytes, hash)).is_err());
        }
        let mut attempts = 0;
        download(&info, |_, hash| {
            attempts += 1;
            read(b"abc", hash)
        })
        .unwrap();
        assert_eq!(attempts, 1);
        info.asset_url = Some(format!("{ROOT}/v1.0.2/{ASSET_NAME}?other"));
        assert!(download::<()>(&info, |_, _| panic!("unexpected request")).is_err());
    }

    #[test]
    #[ignore = "Set VODKA_TEST_MIRROR to an offline mirror directory with index.json and ZIPs"]
    fn verify_signed_mirror_fixture() -> Result<()> {
        let root = PathBuf::from(std::env::var_os("VODKA_TEST_MIRROR").unwrap());
        let index = fs::read_to_string(root.join("index.json"))?;
        let dir = tempfile::tempdir()?;
        for info in verify(&index, &hex::decode(PUBLIC_KEY)?)?
            .into_iter()
            .take(10)
        {
            let tag = format!("v{}", info.latest_version);
            let archive = File::open(root.join(&tag).join(ASSET_NAME))?;
            let file = receive_zip(
                archive,
                dir.path(),
                info.asset_size.unwrap(),
                info.signed_sha256.as_deref().unwrap(),
                |_| {},
            )
            .with_context(|| tag.clone())?;
            install::unpack(file.reopen()?, &tag).with_context(|| tag.clone())?;
            println!("Verified {tag}");
        }
        Ok(())
    }
}

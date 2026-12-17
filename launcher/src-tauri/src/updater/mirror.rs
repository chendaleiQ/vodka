//! Only the launcher chooses URLs. The mirror signs the exact UTF-8 payload,
//! including the version and the digest and size of each archive.
use super::*;
use ring::signature::{ED25519, UnparsedPublicKey};

#[cfg(windows)]
mod winhttp;

const ROOT: &str = "https://codex-reset.opentunnel.asia/vodka-updates";
const PUBLIC_KEY: &str = "33b138476fce9fad82cbae1f60e84d80ad5858e796d9e9c4881ef760e8302f13";
const MAX_INDEX: u64 = 8 * 1024 * 1024;

const SOURCE: &str = "Tencent Cloud";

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
            notes: release.notes,
            asset_size: Some(release.size),
            source: SOURCE,
            signed_sha256: release.sha256,
        });
    }
    Ok(releases)
}

#[derive(Debug)]
pub(super) enum Response {
    Rustls(reqwest::blocking::Response),
    #[cfg(windows)]
    Windows(winhttp::Response),
}

impl Response {
    pub(super) fn content_length(&self) -> Option<u64> {
        match self {
            Self::Rustls(response) => response.content_length(),
            #[cfg(windows)]
            Self::Windows(response) => response.content_length,
        }
    }
}

impl Read for Response {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        match self {
            Self::Rustls(response) => response.read(buf),
            #[cfg(windows)]
            Self::Windows(response) => response.read(buf),
        }
    }
}

// Never pass an arbitrary URL or a server-supplied Location to the OS client.
#[cfg(any(windows, test))]
fn native_url(url: &str) -> Result<reqwest::Url> {
    let path = url.strip_prefix(ROOT).context("unexpected response")?;
    if path != "/index.json" {
        let (version, _) = path
            .strip_prefix("/v")
            .and_then(|rest| rest.split_once('/'))
            .context("unexpected response")?;
        ensure!(archive_url(version)? == url, "unexpected response");
    }
    let parsed = reqwest::Url::parse(url)?;
    ensure!(
        parsed.scheme() == "https" && parsed.as_str() == url,
        "unexpected response"
    );
    Ok(parsed)
}

fn get(url: &str, timeout: Duration) -> Result<Response> {
    // WinHTTP uses the Windows certificate store and system proxy configuration.
    #[cfg(windows)]
    let fallback = |_| winhttp::get(&native_url(url)?, timeout).map(Response::Windows);
    #[cfg(not(windows))]
    let fallback = |reason: &'static str| Err(anyhow!(reason));
    get_with_fallback(url, timeout, fallback)
}

fn get_with_fallback(
    url: &str,
    timeout: Duration,
    fallback: impl FnOnce(&'static str) -> Result<Response>,
) -> Result<Response> {
    for retry in [false, true] {
        let mut builder = reqwest::blocking::Client::builder()
            .connect_timeout(Duration::from_secs(8))
            .timeout(timeout)
            .redirect(reqwest::redirect::Policy::none())
            .user_agent(format!("VODKA-Launcher/{CURRENT_VERSION}"));
        if retry {
            // Some networks advertise IPv6 but cannot reach the TLS endpoint.
            builder = builder.local_address(std::net::IpAddr::V4(std::net::Ipv4Addr::UNSPECIFIED));
        }
        #[cfg(test)]
        if url.starts_with("http://127.0.0.1:") {
            builder = builder.no_proxy();
        }
        let result = builder.build().and_then(|client| {
            client
                .get(url)
                .header(reqwest::header::CACHE_CONTROL, "no-cache")
                .send()
        });
        match result {
            Err(_) if !retry => continue,
            Err(e) if e.is_timeout() => return fallback("timed out"),
            Err(_) => return fallback("connection failed"),
            Ok(response) => {
                let status = response.status();
                if !retry
                    && (status.is_server_error() || status == reqwest::StatusCode::REQUEST_TIMEOUT)
                {
                    continue;
                }
                ensure!(
                    status == reqwest::StatusCode::OK,
                    "HTTP {}",
                    status.as_u16()
                );
                ensure!(response.url().as_str() == url, "unexpected response");
                return Ok(Response::Rustls(response));
            }
        }
    }
    unreachable!()
}

pub(super) fn fetch() -> Result<Vec<UpdateInfo>> {
    read_index(get(&format!("{ROOT}/index.json"), Duration::from_secs(12))?)
}

fn read_index(response: impl Read) -> Result<Vec<UpdateInfo>> {
    let mut text = String::new();
    response
        .take(MAX_INDEX + 1)
        .read_to_string(&mut text)
        .map_err(|_| anyhow!("unexpected response"))?;
    ensure!(text.len() as u64 <= MAX_INDEX, "unexpected response");
    verify(&text, &hex::decode(PUBLIC_KEY)?).map_err(|_| anyhow!("invalid signed index"))
}

fn archive_url(version: &str) -> Result<String> {
    let tag = format!("v{version}");
    ensure!(history::stable(&tag).is_some(), "Unexpected mirror asset");
    Ok(format!("{ROOT}/{tag}/{ASSET_NAME}"))
}

pub(super) fn archive(version: &str) -> Result<Response> {
    get(&archive_url(version)?, Duration::from_secs(300))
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
        assert_eq!(releases[0].source, SOURCE);
        assert_eq!(releases[0].latest_version, "1.0.10");
        assert_eq!(releases[1].notes, "测试\n说明");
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
    fn only_canonical_integrated_versions_can_form_a_download_url() {
        assert_eq!(
            archive_url("1.0.10").unwrap(),
            format!("{ROOT}/v1.0.10/vodka-win64.zip")
        );
        for value in [
            "0.7.6",
            "1.2.3-beta",
            "1.0.1/../",
            "1.0.1?other",
            "https://example.org",
        ] {
            assert!(archive_url(value).is_err());
        }
    }

    #[test]
    fn os_transport_accepts_only_the_same_https_index_or_release() {
        let index = format!("{ROOT}/index.json");
        let archive = archive_url("1.0.10").unwrap();
        for url in [&index, &archive] {
            assert_eq!(native_url(url).unwrap().as_str(), url);
        }
        for url in [
            index.replace("https:", "http:"),
            index.replace("://", "://other.example/"),
            format!("{ROOT}.example/index.json"),
            format!("{ROOT}/../index.json"),
            format!("{ROOT}/v1.0.1/other.zip"),
            format!("{ROOT}/v1.0.1/../{ASSET_NAME}"),
            format!("{archive}?proxy=other"),
            format!("{archive}#fragment"),
        ] {
            assert!(native_url(&url).is_err(), "{url}");
        }
    }

    #[test]
    fn dropped_connections_retry_before_trying_the_os_transport() {
        use std::net::TcpListener;
        let server = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/index.json", server.local_addr().unwrap());
        let serving = std::thread::spawn(move || {
            for _ in 0..2 {
                let (mut stream, _) = server.accept().unwrap();
                let mut byte = [0u8; 1];
                stream.read_exact(&mut byte).unwrap();
                // Close without sending a status line, as with a connection reset.
            }
        });
        let result = get_with_fallback(&url, Duration::from_secs(3), |reason| {
            assert_eq!(reason, "connection failed");
            bail!("Windows error 12007")
        });
        assert_eq!(result.unwrap_err().to_string(), "Windows error 12007");
        serving.join().unwrap();
    }

    #[test]
    fn requests_reject_redirects_and_retry_a_temporary_server_failure() {
        use std::net::TcpListener;
        let server = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/index.json", server.local_addr().unwrap());
        let serving = std::thread::spawn(move || {
            for status in ["503 Unavailable", "200 OK", "302 Found"] {
                let (mut stream, _) = server.accept().unwrap();
                let mut reader = std::io::BufReader::new(&mut stream);
                let mut line = String::new();
                while std::io::BufRead::read_line(&mut reader, &mut line).unwrap() > 0 {
                    if line == "\r\n" {
                        break;
                    }
                    line.clear();
                }
                write!(stream, "HTTP/1.1 {status}\r\nLocation: /unexpected\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").unwrap();
            }
        });
        let request = || {
            get_with_fallback(&url, Duration::from_secs(3), |_| {
                panic!("HTTP responses must not switch transports")
            })
        };
        assert_eq!(request().unwrap().content_length(), Some(0));
        assert_eq!(request().unwrap_err().to_string(), "HTTP 302");
        serving.join().unwrap();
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
    fn signed_size_and_digest_are_required_for_the_download() {
        let (index, key) = signed(json!([release("v1.0.2")]));
        let info = verify(&index.to_string(), &key).unwrap().remove(0);
        let dir = tempfile::tempdir().unwrap();
        let read = |bytes: &[u8]| {
            receive_zip(
                bytes,
                dir.path(),
                info.asset_size.unwrap(),
                &info.signed_sha256,
                |_| {},
            )
        };
        assert_eq!(fs::read(read(b"abc").unwrap().path()).unwrap(), b"abc");
        for bytes in [b"ab".as_slice(), b"abcd", b"bad"] {
            assert!(read(bytes).is_err());
        }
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
                &info.signed_sha256,
                |_| {},
            )
            .with_context(|| tag.clone())?;
            install::unpack(file.reopen()?, &tag).with_context(|| tag.clone())?;
            println!("Verified {tag}");
        }
        Ok(())
    }
}

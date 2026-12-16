//! v1.0.0–v1.0.3 only extracted .dxil, .views and .interface. On first
//! restart, supply omitted binding tables only for our exact packaged shaders.
use std::{
    fs,
    io::{self, Write},
    path::Path,
};

type Shader = (
    &'static str,
    &'static [u8],
    &'static [(&'static str, &'static [u8])],
);
const SHADERS: &[Shader] = include!(concat!(env!("OUT_DIR"), "/upgrade_bindings.rs"));

fn regular(path: &Path, directory: bool) -> bool {
    let Ok(meta) = fs::symlink_metadata(path) else {
        return false;
    };
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return false;
        } // Reparse point.
    }
    if directory {
        meta.is_dir()
    } else {
        meta.is_file()
    }
}

fn fill_missing(dir: &Path, shaders: &[Shader]) -> io::Result<usize> {
    let mut restored = 0;
    for &(shader, bytes, tables) in shaders {
        let file = dir.join(shader);
        if !regular(&file, false)
            || file.metadata()?.len() != bytes.len() as u64
            || fs::read(file)? != bytes
        {
            continue;
        }
        // A custom table alongside the stock DXIL must never be mixed with ours.
        if tables.iter().any(|(name, expected)| {
            let file = dir.join(name);
            file.symlink_metadata().is_ok()
                && (!regular(&file, false)
                    || !file
                        .metadata()
                        .is_ok_and(|m| m.len() == expected.len() as u64)
                    || !fs::read(file).is_ok_and(|content| content == *expected))
        }) {
            continue;
        }
        for &(name, data) in tables {
            let path = dir.join(name);
            if path.try_exists()? {
                continue;
            }
            let mut tmp = tempfile::NamedTempFile::new_in(dir)?;
            tmp.write_all(data)?;
            tmp.persist_noclobber(path)?;
            restored += 1;
        }
    }
    Ok(restored)
}

fn migrate(root: &Path, build: &str) -> io::Result<usize> {
    let dir = root.join("shader-replace");
    if build == "dev"
        || !regular(&dir, true)
        || SHADERS
            .iter()
            .all(|(_, _, tables)| tables.iter().all(|(name, _)| dir.join(name).is_file()))
    {
        return Ok(0);
    }
    let core = root.join("vodka.exe");
    if !regular(&core, false)
        || crate::updater::installed_build_id(&core).as_deref() != Some(build)
        || !crate::pcsetup::can_restore_bundled_bindings(&dir)
    {
        return Ok(0);
    }
    fill_missing(&dir, SHADERS)
}

pub(crate) fn on_start() {
    if let Ok(exe) = std::env::current_exe()
        && let Some(root) = exe.parent()
        && let Err(error) = migrate(root, env!("VODKA_BUILD_ID"))
    {
        // Upstream uses translated shaders if an optimized set is incomplete.
        eprintln!("Could not restore bundled shader bindings: {error}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn leaves_user_files_and_incomplete_custom_sets_alone() {
        let tmp = tempfile::tempdir().unwrap();
        let path = tmp.path();
        let shaders: &[Shader] = &[(
            "a.dxil",
            b"stock",
            &[("a.cbvs", b"one"), ("a.srvs", b"two")],
        )];
        fs::write(path.join("a.dxil"), b"other").unwrap();
        assert_eq!(fill_missing(path, shaders).unwrap(), 0);
        fs::write(path.join("a.dxil"), b"stock").unwrap();
        fs::write(path.join("a.cbvs"), b"custom").unwrap();
        assert_eq!(fill_missing(path, shaders).unwrap(), 0);
        assert_eq!(fs::read(path.join("a.cbvs")).unwrap(), b"custom");
        fs::write(path.join("a.cbvs"), b"one").unwrap();
        assert_eq!(fill_missing(path, shaders).unwrap(), 1);
        assert_eq!(fs::read(path.join("a.srvs")).unwrap(), b"two");
        assert_eq!(fill_missing(path, shaders).unwrap(), 0);
    }

    #[test]
    #[ignore = "Run against the actual package after the Windows release build"]
    fn verify_downloaded_history_fixture_upgrade_bindings() {
        if std::env::var("VODKA_TEST_RELEASE_TAG").unwrap()
            != format!("v{}", env!("CARGO_PKG_VERSION"))
        {
            return;
        }
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let file = fs::File::open(std::env::var_os("VODKA_TEST_RELEASE_ZIP").unwrap()).unwrap();
        let mut zip = zip::ZipArchive::new(file).unwrap();
        zip.extract(root).unwrap();
        let build = crate::updater::installed_build_id(&root.join("vodka.exe")).unwrap();
        let dir = root.join("shader-replace");
        let mut skipped = Vec::new();
        for entry in fs::read_dir(&dir).unwrap() {
            let file = entry.unwrap().path();
            if matches!(
                file.extension().and_then(|s| s.to_str()),
                Some("cbvs" | "srvs" | "tsrvs" | "tuavs")
            ) {
                skipped.push((file.clone(), fs::read(&file).unwrap()));
                fs::remove_file(file).unwrap();
            }
        }
        assert!(skipped.len() >= 16);
        assert_eq!(migrate(root, "wrong build").unwrap(), 0);
        let marker = dir.join(".shader-pack-version");
        fs::write(&marker, b"custom").unwrap();
        assert_eq!(migrate(root, &build).unwrap(), 0);
        assert!(skipped.iter().all(|(file, _)| !file.exists()));
        fs::remove_file(marker).unwrap();
        assert_eq!(migrate(root, &build).unwrap(), skipped.len());
        for (file, expected) in skipped {
            assert_eq!(fs::read(file).unwrap(), expected);
        }
        assert_eq!(migrate(root, &build).unwrap(), 0);
    }
}

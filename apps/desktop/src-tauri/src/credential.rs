use std::{env, fs::File, io::Read, path::{Path, PathBuf}};

#[cfg(target_os = "linux")]
fn open_token(root: &Path) -> Result<File, &'static str> {
    use std::{fs::OpenOptions, os::{fd::{AsRawFd, FromRawFd}, unix::fs::{MetadataExt, OpenOptionsExt}}};

    let directory = OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(root).map_err(|_| "Backend credential directory unavailable")?;
    let meta = directory.metadata().map_err(|_| "Credential metadata unavailable")?;
    // geteuid has no preconditions. The opened directory remains pinned for openat.
    let uid = unsafe { libc::geteuid() };
    if meta.uid() != uid || meta.mode() & 0o077 != 0 {
        return Err("Unsafe credential directory");
    }
    let flags = libc::O_RDONLY | libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC;
    // The path is a constant NUL-terminated basename. Transfer ownership of a
    // successful descriptor to File immediately, including on metadata errors.
    let raw = unsafe { libc::openat(directory.as_raw_fd(), b"api-token\0".as_ptr().cast(), flags) };
    if raw < 0 { return Err("Backend credential unavailable"); }
    let file = unsafe { File::from_raw_fd(raw) };
    let meta = file.metadata().map_err(|_| "Credential metadata unavailable")?;
    if !meta.is_file() || meta.uid() != uid || meta.mode() & 0o077 != 0 || meta.nlink() != 1 {
        return Err("Unsafe backend credential");
    }
    Ok(file)
}

#[cfg(not(target_os = "linux"))]
fn open_token(root: &Path) -> Result<File, &'static str> {
    File::open(root.join("api-token")).map_err(|_| "Backend credential unavailable")
}

pub(crate) fn local_token() -> Result<String, String> {
    let base = env::var_os("XDG_DATA_HOME").filter(|v| !v.is_empty()).map(PathBuf::from)
        .or_else(|| env::var_os("HOME").map(|v| PathBuf::from(v).join(".local/share")))
        .ok_or("Data directory unavailable")?;
    if !base.is_absolute() { return Err("Invalid data directory".into()); }
    let mut bytes = Vec::with_capacity(67);
    open_token(&base.join("nexus/foundation"))?.take(67).read_to_end(&mut bytes)
        .map_err(|_| "Backend credential unavailable")?;
    let value = bytes.strip_suffix(b"\r\n").or_else(|| bytes.strip_suffix(b"\n")).unwrap_or(&bytes);
    if value.len() != 64 || !value.iter().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(c)) {
        return Err("Invalid backend credential".into());
    }
    String::from_utf8(value.to_vec()).map_err(|_| "Invalid backend credential".into())
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    use std::fs;
    use std::os::unix::fs::{symlink, PermissionsExt};
    #[test]
    fn opens_only_private_single_link_tokens() {
        let path = env::temp_dir().join(format!("nexus-credential-test-{}", std::process::id()));
        fs::create_dir(&path).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
        let token = path.join("api-token");
        fs::write(&token, b"fixture").unwrap();
        fs::set_permissions(&token, fs::Permissions::from_mode(0o600)).unwrap();
        assert!(open_token(&path).is_ok());
        fs::hard_link(&token, path.join("other")).unwrap();
        assert!(open_token(&path).is_err());
        fs::remove_file(&token).unwrap();
        symlink("other", &token).unwrap();
        assert!(open_token(&path).is_err());
        fs::remove_dir_all(path).unwrap();
    }
}

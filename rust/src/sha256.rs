//! SHA-256 (FIPS 180-4), as hashlib.sha256 gives it.
//!
//! The hashing is udfkit's (`udfkit::sha256`), which uses the processor's SHA
//! instructions on x86_64 where they are present and its own code elsewhere
//! (arm64 included). Files are hashed in 1 MB pieces, never read whole
//! (DECISIONS §427).

use std::io::Read;

/// The piece a file is read in.
pub const PIECE: usize = 1 << 20;

#[derive(Default)]
pub struct Sha256(udfkit::sha256::Sha256);

impl Sha256 {
    pub fn new() -> Self {
        Sha256(udfkit::sha256::Sha256::new())
    }

    pub fn update(&mut self, data: &[u8]) {
        self.0.update(data);
    }

    pub fn hex(self) -> String {
        self.0.hexdigest()
    }

    /// Feeds a reader to the hash in 1 MB pieces; returns the bytes read.
    pub fn update_from(&mut self, mut r: impl Read) -> std::io::Result<u64> {
        let mut buf = vec![0u8; PIECE];
        let mut n = 0u64;
        loop {
            let got = match r.read(&mut buf) {
                Ok(0) => return Ok(n),
                Ok(k) => k,
                Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                Err(e) => return Err(e),
            };
            self.update(&buf[..got]);
            n += got as u64;
        }
    }
}

/// The hex SHA-256 of a file, read in 1 MB pieces.
pub fn file_hex(path: impl AsRef<std::path::Path>) -> std::io::Result<String> {
    let mut h = Sha256::new();
    h.update_from(std::fs::File::open(path)?)?;
    Ok(h.hex())
}

/// (size, hex SHA-256) of a file, read in 1 MB pieces.
pub fn file_size_hex(path: impl AsRef<std::path::Path>) -> std::io::Result<(u64, String)> {
    let mut h = Sha256::new();
    let n = h.update_from(std::fs::File::open(path)?)?;
    Ok((n, h.hex()))
}

/// The hex SHA-256 of bytes.
pub fn hex_of(data: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(data);
    h.hex()
}

#[cfg(test)]
mod tests {
    #[test]
    fn known() {
        let h = |s: &[u8]| super::hex_of(s);
        assert_eq!(h(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(h(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(h(&[b'a'; 1000]), "41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3");
    }

    #[test]
    fn a_file_larger_than_a_piece_in_pieces() {
        // 2.5 MB, so the file crosses two piece boundaries
        let data: Vec<u8> = (0..(5 * super::PIECE / 2)).map(|i| (i * 31 % 251) as u8).collect();
        let dir = std::env::temp_dir().join(format!("oncemore-sha427-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("big.bin");
        std::fs::write(&path, &data).unwrap();
        let got = super::file_hex(&path).unwrap();
        std::fs::remove_dir_all(&dir).unwrap();
        assert_eq!(got, super::hex_of(&data));
    }
}

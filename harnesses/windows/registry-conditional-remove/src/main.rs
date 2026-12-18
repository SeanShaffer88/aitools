use std::io::{self, ErrorKind};
use winreg::enums::{HKEY_CURRENT_USER, KEY_READ, KEY_WRITE};
use winreg::transaction::Transaction;
use winreg::types::ToRegValue;
use winreg::{RegKey, RegValue};

#[derive(Debug, PartialEq)]
enum Outcome {
    Removed,
    Missing,
    Changed,
}

fn compare_remove(
    root: &RegKey,
    path: &str,
    name: &str,
    expected: &RegValue,
) -> io::Result<Outcome> {
    let tx = Transaction::new()?;
    {
        let key = match root.open_subkey_transacted_with_flags(path, &tx, KEY_READ | KEY_WRITE) {
            Ok(key) => key,
            Err(e) if e.kind() == ErrorKind::NotFound => return Ok(Outcome::Missing),
            Err(e) => return Err(e),
        };
        match key.get_raw_value(name) {
            Ok(actual) if actual == *expected => key.delete_value(name)?,
            Ok(_) => return Ok(Outcome::Changed),
            Err(e) if e.kind() == ErrorKind::NotFound => return Ok(Outcome::Missing),
            Err(e) => return Err(e),
        };
    }
    tx.commit()?;
    Ok(Outcome::Removed)
}

fn main() -> io::Result<()> {
    use std::time::{SystemTime, UNIX_EPOCH};
    use winreg::enums::REG_CREATED_NEW_KEY;
    let root = RegKey::predef(HKEY_CURRENT_USER);
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let path = format!(
        r"Software\AppWrap-Registry-Proof-{}-{nonce}",
        std::process::id()
    );
    let (key, disposition) = root.create_subkey(&path)?;
    if disposition != REG_CREATED_NEW_KEY {
        return Err(io::Error::other("scratch key already existed"));
    }
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| -> io::Result<()> {
        let expected =
            String::from(r#""C:\Synthetic\Original App.exe" --minimized"#).to_reg_value();
        assert_eq!(
            compare_remove(&root, &path, "Fake App", &expected)?,
            Outcome::Missing
        );
        key.set_value("Neighbor", &"leave this alone")?;
        key.set_value("Fake App", &"different target")?;
        assert_eq!(
            compare_remove(&root, &path, "Fake App", &expected)?,
            Outcome::Changed
        );
        assert_eq!(key.get_value::<String, _>("Fake App")?, "different target");
        let wrong_type = RegValue {
            bytes: expected.bytes.clone(),
            vtype: winreg::enums::REG_EXPAND_SZ,
        };
        key.set_raw_value("Fake App", &wrong_type)?;
        assert_eq!(
            compare_remove(&root, &path, "Fake App", &expected)?,
            Outcome::Changed
        );
        assert_eq!(key.get_raw_value("Fake App")?, wrong_type);
        key.set_raw_value("Fake App", &expected)?;
        assert_eq!(
            compare_remove(&root, &path, "Fake App", &expected)?,
            Outcome::Removed
        );
        assert_eq!(
            key.get_raw_value("Fake App").unwrap_err().kind(),
            ErrorKind::NotFound
        );
        assert_eq!(key.get_value::<String, _>("Neighbor")?, "leave this alone");

        key.set_raw_value("Fake App", &expected)?;
        let tx = Transaction::new()?;
        let transactional_key =
            root.open_subkey_transacted_with_flags(&path, &tx, KEY_READ | KEY_WRITE)?;
        assert_eq!(transactional_key.get_raw_value("Fake App")?, expected);
        let newer = String::from("external update").to_reg_value();
        match key.set_raw_value("Fake App", &newer) {
            Ok(()) => {
                let deleted = transactional_key.delete_value("Fake App");
                drop(transactional_key);
                let commit_ok = deleted.is_ok() && tx.commit().is_ok();
                let after = key.get_raw_value("Fake App");
                if commit_ok && matches!(&after, Err(e) if e.kind() == ErrorKind::NotFound) {
                    return Err(io::Error::other("UNSAFE: a concurrent edit succeeded, then the stale transaction committed and erased it"));
                }
                assert!(!commit_ok);
                assert_eq!(after?, newer);
                println!("Concurrent edit kept; stale transaction did not commit.");
            }
            Err(error) => {
                drop(transactional_key);
                drop(tx);
                assert_eq!(key.get_raw_value("Fake App")?, expected);
                println!("Concurrent edit refused by Windows while transaction open: {error}");
            }
        }
        println!("PASS: exact, missing, changed, wrong type, neighbor, interleaved edit");
        Ok(())
    }));
    drop(key);
    root.delete_subkey_all(&path)?;
    result.unwrap_or_else(|panic| std::panic::resume_unwind(panic))
}

use rusqlite::{Connection, Result};

pub fn open_and_migrate(path: &str) -> Result<Connection> {
    let conn = Connection::open(path)?;
    conn.pragma_update(None, "journal_mode", "WAL")?;
    conn.pragma_update(None, "foreign_keys", "ON")?;
    conn.execute_batch(include_str!("../migrations/001_init.sql"))?;
    Ok(conn)
}

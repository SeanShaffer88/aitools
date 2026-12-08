local _, ns = ...
ns.CURRENT_SCHEMA = 2

function ns.MigrateDB(db)
  db = db or {}
  local v = db.schemaVersion or 0
  if v < 1 then
    db.schemaVersion = 1
    db.enabled = db.enabled ~= false
    db.profiles = db.profiles or {}
  end
  if db.schemaVersion < 2 then
    db.global = db.global or { enabled = db.enabled ~= false }
    db.enabled = nil
    db.schemaVersion = 2
  end
  return db
end

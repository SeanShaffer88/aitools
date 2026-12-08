local _, ns = ...
ns.L = setmetatable({
  LOADED = "ModularAddon initialized.",
  TRACKER_START = "Combat tracker started.",
  TRACKER_STOP = "Combat tracker stopped.",
  SETTINGS_TITLE = "ModularAddon",
}, {
  __index = function(_, key) return key end,
})

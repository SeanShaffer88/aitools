local _, ns = ...
ns.commands = {}

function ns.RegisterSlashCommand(name, fn)
  ns.commands[name:lower()] = fn
end

function ns.DispatchSlash(msg)
  local cmd, rest = (msg or ""):match("^%s*(%S*)%s*(.*)$")
  cmd = (cmd or ""):lower()
  local handler = ns.commands[cmd] or ns.commands["help"]
  if handler then return handler(rest) end
end

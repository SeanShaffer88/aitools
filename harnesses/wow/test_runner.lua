-- Zero-dependency offline Lua test runner for World of Warcraft addons
-- Usage: lua harnesses/wow/test_runner.lua <addon_dir> <test_spec.lua> [toc_file]

local script_dir = arg[0]:match("^(.*)[/\\]") or "."
dofile(script_dir .. "/wow_api_mock.lua")

local addon_dir = arg[1]
local test_file = arg[2]
local toc_override = arg[3]

if not addon_dir or not test_file then
  io.stderr:write("Usage: lua test_runner.lua <addon_dir> <test_spec.lua> [toc_file]\n")
  os.exit(2)
end

local passed, failed = 0, 0
local current_suite = "root"

function _G.describe(name, fn)
  current_suite = name
  print("SUITE: " .. name)
  fn()
end

function _G.it(name, fn)
  local ok, err = pcall(fn)
  if ok then
    passed = passed + 1
    print("  PASS: " .. name)
  else
    failed = failed + 1
    io.stderr:write("  FAIL: [" .. current_suite .. "] " .. name .. " -> " .. tostring(err) .. "\n")
  end
end

function _G.assert_eq(actual, expected, msg)
  if actual ~= expected then
    error((msg or "assert_eq failed") .. ": expected " .. tostring(expected) .. ", got " .. tostring(actual), 2)
  end
end

function _G.assert_truthy(val, msg)
  if not val then
    error((msg or "assert_truthy failed") .. ": got " .. tostring(val), 2)
  end
end

function _G.assert_error(fn, msg)
  local ok = pcall(fn)
  if ok then error(msg or "assert_error failed: expected error", 2) end
end

local function load_toc(dir, toc_path)
  local fh, err = io.open(toc_path, "r")
  if not fh then error("Cannot open TOC: " .. tostring(err)) end
  local addon_name = toc_path:match("([^/\\]+)%.toc$") or "TestAddon"
  local ns = {}
  for line in fh:lines() do
    local trimmed = line:gsub("\r$", ""):match("^%s*(.-)%s*$")
    if trimmed ~= "" and not trimmed:match("^#") then
      local rel = trimmed:gsub("\\", "/")
      if rel:match("%.lua$") then
        local full = dir .. "/" .. rel
        local chunk, lerr = loadfile(full)
        if not chunk then error("Failed loading " .. full .. ": " .. tostring(lerr)) end
        chunk(addon_name, ns)
      end
    end
  end
  fh:close()
  return addon_name, ns
end

if toc_override then
  load_toc(addon_dir, toc_override)
end

dofile(test_file)

print(string.format("\nSummary: %d passed, %d failed", passed, failed))
os.exit(failed == 0 and 0 or 1)

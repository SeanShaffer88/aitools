-- Offline World of Warcraft Lua API mock harness for unit testing addons
-- Compatible with Lua 5.1 / LuaJIT / Lua 5.4

local WoWMock = {
  _frames = {},
  _events = {},
  _timers = {},
  _time = 1000.0,
  _chat_log = {},
  _settings_categories = {},
  _cvars = {
    uiScale = "1.0",
    locale = "enUS",
  },
  _player = {
    name = "TestHero",
    realm = "Area52",
    class = "Warrior",
    classFile = "WARRIOR",
    classId = 1,
    level = 80,
    health = 100000,
    healthMax = 100000,
    inCombat = false,
  },
}

_G.WoWMock = WoWMock
_G.SlashCmdList = _G.SlashCmdList or {}

local FrameMT = {}
FrameMT.__index = FrameMT

function FrameMT:RegisterEvent(event)
  self._events[event] = true
  WoWMock._events[event] = WoWMock._events[event] or {}
  WoWMock._events[event][self] = true
end

function FrameMT:UnregisterEvent(event)
  self._events[event] = nil
  if WoWMock._events[event] then
    WoWMock._events[event][self] = nil
  end
end

function FrameMT:UnregisterAllEvents()
  for ev in pairs(self._events) do
    self:UnregisterEvent(ev)
  end
end

function FrameMT:IsEventRegistered(event)
  return self._events[event] == true
end

function FrameMT:SetScript(scriptType, fn)
  self._scripts[scriptType] = fn
end

function FrameMT:GetScript(scriptType)
  return self._scripts[scriptType]
end

function FrameMT:HookScript(scriptType, fn)
  local prev = self._scripts[scriptType]
  self._scripts[scriptType] = function(...)
    if prev then prev(...) end
    return fn(...)
  end
end

function FrameMT:Show() self._shown = true end
function FrameMT:Hide() self._shown = false end
function FrameMT:IsShown() return self._shown == true end
function FrameMT:SetSize(w, h) self._w, self._h = w, h end
function FrameMT:GetSize() return self._w or 0, self._h or 0 end
function FrameMT:SetWidth(w) self._w = w end
function FrameMT:SetHeight(h) self._h = h end
function FrameMT:SetPoint(...) self._points[#self._points + 1] = { ... } end
function FrameMT:ClearAllPoints() self._points = {} end
function FrameMT:SetMovable(v) self._movable = not not v end
function FrameMT:EnableMouse(v) self._mouse = not not v end
function FrameMT:RegisterForDrag(...) self._drag = { ... } end
function FrameMT:StartMoving() self._moving = true end
function FrameMT:StopMovingOrSizing() self._moving = false end
function FrameMT:SetText(t) self._text = tostring(t or "") end
function FrameMT:GetText() return self._text or "" end
function FrameMT:GetName() return self._name end

function FrameMT:CreateFontString(name)
  return _G.CreateFrame("FontString", name, self)
end

function FrameMT:CreateTexture(name)
  return _G.CreateFrame("Texture", name, self)
end

function _G.CreateFrame(frameType, name, parent, template)
  local frame = setmetatable({
    _type = frameType or "Frame",
    _name = name,
    _parent = parent,
    _template = template,
    _events = {},
    _scripts = {},
    _points = {},
    _shown = true,
  }, FrameMT)
  WoWMock._frames[#WoWMock._frames + 1] = frame
  if name then _G[name] = frame end
  return frame
end

_G.UIParent = _G.CreateFrame("Frame", "UIParent")
_G.DEFAULT_CHAT_FRAME = {
  AddMessage = function(_, msg)
    WoWMock._chat_log[#WoWMock._chat_log + 1] = tostring(msg)
  end,
}

function _G.GetTime() return WoWMock._time end
function _G.GetLocale() return WoWMock._cvars.locale or "enUS" end
function _G.GetCVar(k) return WoWMock._cvars[k] end
function _G.SetCVar(k, v) WoWMock._cvars[k] = tostring(v) end
function _G.UnitName(unit)
  if unit == "player" then return WoWMock._player.name, WoWMock._player.realm end
  return "Unknown", nil
end
function _G.UnitClass(unit)
  if unit == "player" then
    return WoWMock._player.class, WoWMock._player.classFile, WoWMock._player.classId
  end
  return "Unknown", "UNKNOWN", 0
end
function _G.UnitLevel(unit) return unit == "player" and WoWMock._player.level or 1 end
function _G.UnitHealth(unit) return unit == "player" and WoWMock._player.health or 0 end
function _G.UnitHealthMax(unit) return unit == "player" and WoWMock._player.healthMax or 1 end
function _G.InCombatLockdown() return WoWMock._player.inCombat == true end
function _G.IsLoggedIn() return true end
function _G.hooksecurefunc(tbl, name, fn)
  if type(tbl) == "string" then
    fn = name; name = tbl; tbl = _G
  end
  local orig = tbl[name]
  tbl[name] = function(...)
    local res = orig and { orig(...) } or {}
    fn(...)
    return (table.unpack or unpack)(res)
  end
end

_G.C_Timer = {
  After = function(delay, fn)
    WoWMock._timers[#WoWMock._timers + 1] = { at = WoWMock._time + delay, fn = fn, cancelled = false }
  end,
  NewTimer = function(delay, fn)
    local t = { at = WoWMock._time + delay, fn = fn, cancelled = false }
    function t:Cancel() self.cancelled = true end
    WoWMock._timers[#WoWMock._timers + 1] = t
    return t
  end,
}

_G.C_AddOns = {
  GetAddOnMetadata = function(addon, field)
    return (WoWMock._addon_meta and WoWMock._addon_meta[addon] and WoWMock._addon_meta[addon][field]) or "1.0.0"
  end,
  IsAddOnLoaded = function() return true, true end,
}

_G.Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local cat = { _frame = frame, _name = name, ID = name }
    function cat:GetID() return self.ID end
    WoWMock._settings_categories[name] = cat
    return cat
  end,
  RegisterAddOnCategory = function(cat)
    WoWMock._settings_categories[cat._name or tostring(cat)] = cat
  end,
  OpenToCategory = function(id)
    WoWMock._last_opened_category = id
  end,
}

function WoWMock.FireEvent(event, ...)
  local listeners = WoWMock._events[event]
  if not listeners then return 0 end
  local count = 0
  for frame in pairs(listeners) do
    local handler = frame:GetScript("OnEvent")
    if handler then
      handler(frame, event, ...)
      count = count + 1
    end
  end
  return count
end

function WoWMock.AdvanceTime(seconds)
  WoWMock._time = WoWMock._time + seconds
  local pending = {}
  for _, t in ipairs(WoWMock._timers) do
    if not t.cancelled and t.at <= WoWMock._time then
      t.fn()
    elseif not t.cancelled then
      pending[#pending + 1] = t
    end
  end
  WoWMock._timers = pending
end

function WoWMock.SimulateSlash(cmd, msg)
  for key, handler in pairs(_G.SlashCmdList) do
    local i = 1
    while _G["SLASH_" .. key .. i] do
      if _G["SLASH_" .. key .. i]:lower() == cmd:lower() then
        handler(msg or "")
        return true
      end
      i = i + 1
    end
  end
  return false
end

function WoWMock.ResetWorld()
  WoWMock._frames = {}
  WoWMock._events = {}
  WoWMock._timers = {}
  WoWMock._chat_log = {}
  WoWMock._time = 1000.0
end

return WoWMock

local ADDON_NAME, ns = ...

ns.name = ADDON_NAME
ns.modules = {}
ns.events = {}

local bus = CreateFrame("Frame")
bus:SetScript("OnEvent", function(_, event, ...)
    local listeners = ns.events[event]
    if not listeners then return end
    for _, entry in ipairs(listeners) do
        entry.fn(entry.target, event, ...)
    end
end)

function ns:RegisterEvent(event, method)
    if not self.events[event] then
        self.events[event] = {}
        bus:RegisterEvent(event)
    end
    local fn = type(method) == "function" and method or self[method]
    table.insert(self.events[event], { target = self, fn = fn })
end

function ns:NewModule(moduleName)
    local mod = {
        name = moduleName,
        enabled = false,
        RegisterEvent = function(selfMod, event, method)
            if not ns.events[event] then
                ns.events[event] = {}
                bus:RegisterEvent(event)
            end
            local fn = type(method) == "function" and method or selfMod[method]
            table.insert(ns.events[event], { target = selfMod, fn = fn })
        end,
    }
    self.modules[moduleName] = mod
    return mod
end

function ns:RegisterChatCommand(cmd, handler)
    local key = cmd:upper()
    _G["SLASH_" .. key .. "1"] = "/" .. cmd:lower()
    SlashCmdList[key] = function(msg)
        if type(handler) == "function" then handler(msg) else ns[handler](ns, msg) end
    end
end

ns:RegisterEvent("ADDON_LOADED", function(self, _, loaded)
    if loaded ~= ADDON_NAME then return end
    if self.InitDB then self:InitDB() end
    if self.InitOptions then self:InitOptions() end
    for _, mod in pairs(self.modules) do
        if mod.OnInitialize then mod:OnInitialize() end
    end
end)

ns:RegisterEvent("PLAYER_LOGIN", function(self)
    for _, mod in pairs(self.modules) do
        mod.enabled = true
        if mod.OnEnable then mod:OnEnable() end
    end
end)

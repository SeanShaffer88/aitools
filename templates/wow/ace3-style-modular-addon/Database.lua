local _, ns = ...

local DEFAULTS = {
    profile = {
        enabled = true,
        announce = false,
        threshold = 5,
    },
}

local function ApplyDefaults(dst, src)
    for k, v in pairs(src) do
        if type(v) == "table" then
            dst[k] = type(dst[k]) == "table" and dst[k] or {}
            ApplyDefaults(dst[k], v)
        elseif dst[k] == nil then
            dst[k] = v
        end
    end
end

function ns:InitDB()
    AceStyleDemoDB = AceStyleDemoDB or {}
    ApplyDefaults(AceStyleDemoDB, DEFAULTS)
    self.db = AceStyleDemoDB
end

function ns:ResetProfile()
    AceStyleDemoDB.profile = {}
    ApplyDefaults(AceStyleDemoDB.profile, DEFAULTS.profile)
    print(("|cff33ff99%s|r: profile reset to defaults."):format(self.name))
end

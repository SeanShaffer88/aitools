local ADDON_NAME, ns = ...

local DEFAULTS = {
    minimap = { hide = false, minimapPos = 225 },
    clicks = 0,
}

local function CopyDefaults(dst, src)
    for k, v in pairs(src) do
        if type(v) == "table" then
            dst[k] = type(dst[k]) == "table" and dst[k] or {}
            CopyDefaults(dst[k], v)
        elseif dst[k] == nil then
            dst[k] = v
        end
    end
end

function ns:OnLeftClick()
    self.db.clicks = (self.db.clicks or 0) + 1
    print(("|cff33ff99%s|r: left-clicked (%d)"):format(ADDON_NAME, self.db.clicks))
end

function ns:OnRightClick()
    self.db.minimap.hide = not self.db.minimap.hide
    if self.RefreshMinimapButton then self:RefreshMinimapButton() end
end

local f = CreateFrame("Frame")
f:RegisterEvent("ADDON_LOADED")
f:SetScript("OnEvent", function(_, _, loaded)
    if loaded ~= ADDON_NAME then return end
    MinimapDemoDB = MinimapDemoDB or {}
    CopyDefaults(MinimapDemoDB, DEFAULTS)
    ns.db = MinimapDemoDB
    if ns.InitMinimapButton then ns:InitMinimapButton() end
end)

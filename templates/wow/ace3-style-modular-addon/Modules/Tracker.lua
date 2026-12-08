local _, ns = ...

local Tracker = ns:NewModule("Tracker")

function Tracker:OnInitialize()
    self.seen = 0
end

function Tracker:OnEnable()
    self:RegisterEvent("ZONE_CHANGED_NEW_AREA", "OnZoneChanged")
end

function Tracker:OnZoneChanged()
    if not ns.db or not ns.db.profile.enabled then return end
    self.seen = self.seen + 1
    if ns.db.profile.announce then
        print(("|cff33ff99%s|r: zone change #%d"):format(ns.name, self.seen))
    end
end

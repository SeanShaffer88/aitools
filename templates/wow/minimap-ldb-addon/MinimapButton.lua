local ADDON_NAME, ns = ...

local function UpdateAngle(btn, angleDeg)
    local rad = math.rad(angleDeg or 225)
    local radius = 80
    btn:ClearAllPoints()
    btn:SetPoint("CENTER", Minimap, "CENTER", math.cos(rad) * radius, math.sin(rad) * radius)
end

function ns:InitMinimapButton()
    local ldb = LibStub and LibStub("LibDataBroker-1.1", true)
    local icon = LibStub and LibStub("LibDBIcon-1.0", true)
    if ldb and icon then
        local obj = ldb:NewDataObject(ADDON_NAME, {
            type = "launcher",
            icon = "Interface\\Icons\\INV_Misc_Gear_01",
            OnClick = function(_, button)
                if button == "RightButton" then ns:OnRightClick() else ns:OnLeftClick() end
            end,
            OnTooltipShow = function(tip)
                tip:AddLine(ADDON_NAME)
                tip:AddLine("Left-Click: Trigger action", 1, 1, 1)
                tip:AddLine("Right-Click: Toggle minimap icon", 0.8, 0.8, 0.8)
            end,
        })
        icon:Register(ADDON_NAME, obj, self.db.minimap)
        self.RefreshMinimapButton = function()
            if self.db.minimap.hide then icon:Hide(ADDON_NAME) else icon:Show(ADDON_NAME) end
        end
        return
    end

    -- Standalone fallback when LibDBIcon is not embedded
    local btn = CreateFrame("Button", ADDON_NAME .. "MinimapButton", Minimap)
    btn:SetSize(31, 31)
    btn:SetFrameStrata("MEDIUM")
    btn:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    btn:RegisterForDrag("LeftButton")
    btn:SetNormalTexture("Interface\\Icons\\INV_Misc_Gear_01")
    UpdateAngle(btn, self.db.minimap.minimapPos)

    btn:SetScript("OnClick", function(_, button)
        if button == "RightButton" then ns:OnRightClick() else ns:OnLeftClick() end
    end)
    btn:SetScript("OnDragStart", function(selfBtn)
        selfBtn:SetScript("OnUpdate", function()
            local mx, my = Minimap:GetCenter()
            local cx, cy = GetCursorPosition()
            local scale = Minimap:GetEffectiveScale()
            local angle = math.deg(math.atan2((cy / scale) - my, (cx / scale) - mx))
            ns.db.minimap.minimapPos = angle
            UpdateAngle(selfBtn, angle)
        end)
    end)
    btn:SetScript("OnDragStop", function(selfBtn) selfBtn:SetScript("OnUpdate", nil) end)
    btn:SetScript("OnEnter", function(selfBtn)
        GameTooltip:SetOwner(selfBtn, "ANCHOR_LEFT")
        GameTooltip:AddLine(ADDON_NAME)
        GameTooltip:AddLine("Left-Click: Trigger | Drag: Move", 1, 1, 1)
        GameTooltip:Show()
    end)
    btn:SetScript("OnLeave", function() GameTooltip:Hide() end)

    self.RefreshMinimapButton = function()
        if self.db.minimap.hide then btn:Hide() else btn:Show() end
    end
    self:RefreshMinimapButton()
end

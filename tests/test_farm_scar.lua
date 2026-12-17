if not CrucibleFarm_Start then dofile("src/crucible_farm.scar") end

local game = {rate = 8, wonderProtected = false, paused = false, win = false, rule = nil}

MTF_ROGUE_CUSTOM = 1
mission_name = "Lost Desert"
IS_MPMATCH = false
IS_COOP = false
ROGUE_HUMAN_PLAYERS = {1}
is_rogue_unpaused = true
states = {game = {second = 0}}
Rogue_Conq_Score = 0
Rogue_Score_PerTick = 4.1265
sideObjectivesCompleted = 0
eg_player_wonder = {}
OBJ_PROTECT_WONDER = {}
OBJ_DESTROY_BUILDINGS = {}
OBJ_ENEMY_TREBUCHETS = {}
SOBJ_BRONZE_I = {KPI = 2400}
SOBJ_GOLD_I = {KPI = 6800}
SOBJ_DIAMOND_I = {KPI = 19200}

function Misc_IsDevMode() return true end
function Game_HasMatchTypeFlag(flag) return flag == MTF_ROGUE_CUSTOM end
function Rogue_Lost_Desert_SetupOutlaws() end
function Tughlaq_SpawnPickups() end
function Game_IsPaused() return game.paused end
function World_GetGameTicks() return 15 end
function Game_GetSPDifficulty() return 7 end
function EGroup_CountSpawned() return 1 end
function EGroup_GetEntityAt() return eg_player_wonder end
function Entity_IsInvulnerable() return game.wonderProtected end
function EGroup_SetInvulnerable(_, value) game.wonderProtected = value end
function Game_GetSimRate() return game.rate end
function Game_SetSimRate(rate) game.rate = rate end
function Rule_AddInterval(rule) game.rule = rule end
function Rule_Remove(rule)
    assert(rule == game.rule)
    game.rule = nil
end
function Objective_IsStarted(objective) return objective.started end
function Objective_IsComplete(objective) return objective.complete end
function Objective_Complete(objective)
    objective.complete = true
    if objective == OBJ_PROTECT_WONDER then
        game.win = true
    elseif objective.side then
        sideObjectivesCompleted = sideObjectivesCompleted + 1
    end
end

IS_COOP = true
CrucibleFarm_Start("diamond", "a1", 256)
assert(game.rule == nil and game.rate == 8 and not game.wonderProtected)
IS_COOP = false
mission_name = "Other"
CrucibleFarm_Start("gold", "a6", 256)
assert(game.rule == nil and game.rate == 8 and not game.wonderProtected)
mission_name = "Thunder & Trumpets"
local pickups = Tughlaq_SpawnPickups
Tughlaq_SpawnPickups = nil
CrucibleFarm_Start("gold", "a7", 256)
assert(game.rule == nil and game.rate == 8)
Tughlaq_SpawnPickups = pickups
OBJ_CaptureFortresses = {started = true}
started_objectives = {OBJ_CaptureFortresses}
CrucibleFarm_Start("gold", "a8", 256)
assert(game.rule and game.wonderProtected)
game.rule()
assert(not OBJ_CaptureFortresses.complete)
CrucibleFarm_Stop()
mission_name = "Lost Desert"
states.game.second = 1
CrucibleFarm_Start("diamond", "a2", 256)
assert(game.rule == nil)

states.game.second = 0
CrucibleFarm_Start("diamond", "a3", 256)
assert(game.rule and game.rate == 256 and game.wonderProtected)

OBJ_DESTROY_BUILDINGS.started = true
OBJ_ENEMY_TREBUCHETS.started = true
local first = {started = true, side = true}
local second = {started = true, side = true}
local extra = {started = true, side = true}
started_objectives = {OBJ_DESTROY_BUILDINGS, OBJ_ENEMY_TREBUCHETS, first, second, extra}
game.rule()
game.rule()
game.rule()
assert(first.complete and second.complete and not extra.complete)
assert(not OBJ_DESTROY_BUILDINGS.complete and not OBJ_ENEMY_TREBUCHETS.complete)
assert(sideObjectivesCompleted == 2)

SOBJ_GOLD_I.complete = true
Rogue_Conq_Score = 6810
game.rule()
assert(Rogue_Score_PerTick == 8.253 and not game.win)
game.rule()
assert(Rogue_Score_PerTick == 8.253)
Rogue_Conq_Score = 19220
SOBJ_DIAMOND_I.complete = true
game.rule()
assert(game.win and game.rule == nil and game.rate == 8 and not game.wonderProtected)

game.win = false
Rogue_Conq_Score = 0
Rogue_Score_PerTick = 4.1265
CrucibleFarm_Start("bronze", "a4", 128)
assert(game.rule and game.rate == 128)
CrucibleFarm_Stop()
assert(not game.win and game.rule == nil and game.rate == 8 and Rogue_Score_PerTick == 4.1265)

CrucibleFarm_Start("bronze", "a5", 256)
assert(game.rule)
states.game.second = 1230
game.rule()
assert(not game.win and game.rule == nil and game.rate == 8 and not game.wonderProtected)

-- Replay the installed score formula at the measured Absurd difficulty and 22 mutators.
local function simulate(name)
    states.game.second = 0
    Rogue_Conq_Score = 0
    Rogue_Score_PerTick = 4.1265
    SOBJ_BRONZE_I.complete, SOBJ_GOLD_I.complete, SOBJ_DIAMOND_I.complete = false, false, false
    game.win, started_objectives, sideObjectivesCompleted = false, {}, 0
    CrucibleFarm_Start(name, "aa", 256)
    assert(game.rule)
    local target = CrucibleFarmRun.medal.KPI
    for t = 1, 1200 do
        states.game.second = t
        local fullRate = Rogue_Score_PerTick * 8
        Rogue_Conq_Score = fullRate * (t < 480 and t*t/960 or t-240)
        for _, medal in ipairs({SOBJ_BRONZE_I, SOBJ_GOLD_I, SOBJ_DIAMOND_I}) do
            medal.complete = Rogue_Conq_Score >= medal.KPI
        end
        game.rule()
        if not game.rule then break end
    end
    assert(game.win and Rogue_Conq_Score >= target and Rogue_Conq_Score < 19500)
    assert(game.rate == 8 and not game.wonderProtected and CrucibleFarmRun == nil)
end

-- Expose only the expected mission hook in each simulated game.
local missions = {
    ["Lost Desert"] = "Rogue_Lost_Desert_SetupOutlaws",
    ["Thunder & Trumpets"] = "Tughlaq_SpawnPickups",
    ["Contested Coastline"] = "Rogue_Coastline_SetupOutlaws",
    ["Forest Lords"] = "Rogue_Forest_SetupOutlaws",
    ["Daimyo Dynamics"] = "Daimyo_InitUniquePOIs",
    ["Watch Your Steppe"] = "Steppe_SpawnSites",
    ["Scottish Isthmus"] = "Isthmus_SpawnPickups",
    ["Sea Raiders"] = "Rogue_Sea_Raiders_SetupOutlaws"
}
Rogue_Lost_Desert_SetupOutlaws, Tughlaq_SpawnPickups = nil, nil
local count = 0
for mission, hook in pairs(missions) do
    mission_name = mission
    assert(not CrucibleFarm_IsSoloCustom())
    _G[hook] = function() end
    assert(CrucibleFarm_Map() == _G[hook])
    IS_COOP = true
    assert(not CrucibleFarm_IsSoloCustom())
    IS_COOP = false
    for _, name in ipairs({"bronze", "gold", "diamond"}) do
        simulate(name)
        count = count + 1
    end
    _G[hook] = nil
end
assert(count == 24)
print("SCAR simulation passed for all 24 map and medal combinations")

-- Cheat codes for PCSX-Redux: File > Open Lua Console or the start option -dofile <this file>. Set a code to true to switch it on.
-- The Bistro - Masters of Food and Wine
cheats = {
    { name = 'Funds of 90 million yen', on = false,
      { 0xD0010448, 0x0004 }, { 0x800C8558, 0x4A80 }, { 0xD0010448, 0x0004 }, { 0x800C855A, 0x055D }, { 0xD0010448, 0x0009 }, { 0x800D1078, 0x4A80 }, { 0xD0010448, 0x0009 }, { 0x800D107A, 0x055D }, { 0xD0010448, 0x0008 }, { 0x800D56D0, 0x4A80 }, { 0xD0010448, 0x0008 }, { 0x800D56D2, 0x055D } },
    { name = 'Sales of the day 3 million yen', on = false,
      { 0xD0010448, 0x0004 }, { 0x800C8534, 0xC6C0 }, { 0xD0010448, 0x0004 }, { 0x800C8536, 0x002D }, { 0xD0010448, 0x0009 }, { 0x800D1054, 0xC6C0 }, { 0xD0010448, 0x0009 }, { 0x800D1056, 0x002D }, { 0xD0010448, 0x0008 }, { 0x800D56AC, 0xC6C0 }, { 0xD0010448, 0x0008 }, { 0x800D56AE, 0x002D } },
    { name = 'No dirt', on = false,
      { 0xD0010448, 0x0004 }, { 0x300C85E8, 0x0000 }, { 0xD0010448, 0x0009 }, { 0x300D1108, 0x0000 }, { 0xD0010448, 0x0008 }, { 0x300D5760, 0x0000 } },
    { name = 'The clock stands still', on = false,
      { 0xD0010448, 0x0004 }, { 0x300C8451, 0x0000 }, { 0xD0010448, 0x0009 }, { 0x300D0F71, 0x0000 }, { 0xD0010448, 0x0008 }, { 0x300D55C9, 0x0000 } },
    { name = 'All places completed', on = false,
      { 0x80010456, 0x7FFF } },
}
cheatlistener = PCSX.Events.createEventListener('GPU::Vsync', function()
    local m = PCSX.getMemPtr()
    local function put(kind, at, v)
        m[at] = v % 256
        if kind == 0x80 then m[at + 1] = math.floor(v / 256) % 256 end
    end
    for _, c in ipairs(cheats) do
        local i = c.on and 1 or #c + 1
        while i <= #c do
            local kind, at, v = math.floor(c[i][1] / 0x1000000), c[i][1] % 0x200000, c[i][2]
            if kind == 0x50 then
                local n = c[i + 1]
                for k = 0, math.floor(at / 256) % 256 - 1 do put(math.floor(n[1] / 0x1000000), n[1] % 0x200000 + k * (at % 256), n[2] + k * v) end
                i = i + 1
            elseif kind >= 0xD0 then
                local have, how = kind >= 0xE0 and m[at] or m[at] + 256 * m[at + 1], kind % 16
                if not (how == 0 and have == v or how == 1 and have ~= v or how == 2 and have < v or how == 3 and have > v) then i = i + 1 end
            else put(kind, at, v) end
            i = i + 1
        end
    end
end)

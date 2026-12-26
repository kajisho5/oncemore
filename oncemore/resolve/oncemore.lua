-- Send to oncemore: from DaVinci Resolve's menu to a disc project (oncemore, DECISIONS §573).
-- Workspace > Scripts > oncemore, in the free Resolve and in Studio.
--
-- It renders the current timeline from its start to its end with the settings of the Deliver page, makes an oncemore
-- project with that video and a chapter at each of the timeline's markers, and opens it. It changes nothing of the
-- timeline, and never writes into a folder that is there already.

local MAC, WINDOWS = package.config:sub(1, 1) == "/" and (os.getenv("HOME") or ""):sub(1, 7) == "/Users/", package.config:sub(1, 1) == "\\"
local SEP = WINDOWS and "\\" or "/"

local function shell(s) -- one word of a command line
  if WINDOWS then return '"' .. s:gsub('"', "") .. '"' end
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

-- What a person is told: in the console, and in a window where the system has one to give
local function say(text, japanese)
  if MAC and japanese then
    local ask = io.popen("defaults read -g AppleLanguages 2>/dev/null")
    local first = ask and ask:read("*a"):match("%a+") or ""
    if ask then ask:close() end
    if first == "ja" then text = japanese end
  end
  print("oncemore: " .. text)
  if MAC then
    os.execute("osascript -e " .. shell('display dialog "' .. text:gsub('[\\"]', "\\%0") .. '" with title "oncemore" buttons {"OK"} default button 1') .. " >/dev/null 2>&1 &")
  elseif WINDOWS then
    os.execute('start "" mshta "javascript:new ActiveXObject(\'WScript.Shell\').Popup(\'' .. text:gsub("[\\'\"%%&<>|^]", " ") .. "',0,'oncemore');close()\"")
  end
end

local function find_resolve()
  if resolve then return resolve end
  if Resolve then return Resolve() end
  if bmd and bmd.scriptapp then return bmd.scriptapp("Resolve") end
end

local function wait(seconds)
  if bmd and bmd.wait then return bmd.wait(seconds) end
  local till = os.time() + seconds
  while os.time() < till do end
end

local function exists(path)
  local f = io.open(path, "rb")
  if f then f:close() end
  return f ~= nil
end

local function make_folder(path)
  if WINDOWS then os.execute("mkdir " .. shell(path)) else os.execute("mkdir -p " .. shell(path)) end
end

local function json(s)
  return '"' .. s:gsub('[%z\1-\31"\\\127]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
end

-- A timeline's name as a folder's
local function file_name(name)
  -- (Windows' commands and Lua's files read a path in the system's own letters, Resolve in UTF-8: only ASCII is the same in both)
  if WINDOWS then name = name:gsub("[\128-\255]+", " ") end
  name = name:gsub('[%z\1-\31/\\:*?"<>|]', " "):gsub("%s+", " "):gsub("^[%s.]+", ""):gsub("[%s.]+$", "")
  if #name > 120 then -- (cut between two letters)
    local n = 120
    while n > 0 and name:byte(n + 1) >= 0x80 and name:byte(n + 1) < 0xC0 do n = n - 1 end
    name = name:sub(1, n)
  end
  return name == "" and "timeline" or name
end

-- "59.94 DF" as the frames that really pass in a second
local function frame_rate(text)
  local n = tonumber(tostring(text or ""):match("[%d.]+")) or 30
  local whole = math.floor(n + 0.5)
  return math.abs(n - whole) > 0.005 and whole * 1000 / 1001 or whole
end

local function clock(seconds)
  local ms = math.floor(seconds * 1000 + 0.5)
  return string.format("%02d:%02d:%02d.%03d", math.floor(ms / 3600000), math.floor(ms / 60000) % 60, math.floor(ms / 1000) % 60, ms % 1000)
end

-- The project: the video, and a chapter at each marker
local function project_text(name, video, markers, rate, wide, length)
  local frames, last = {}, nil
  for frame in pairs(markers) do -- (Resolve keeps a marker past the end of the last clip)
    if frame >= 0 and frame < length - 1 then frames[#frames + 1] = frame end
  end
  table.sort(frames)
  local chapters = {}
  for _, frame in ipairs(frames) do
    local at, called = clock(frame / rate), tostring(markers[frame].name or "")
    if #chapters == 0 and frame / rate <= 0.5 then at = "00:00:00.000" end
    if #chapters == 0 and at ~= "00:00:00.000" then chapters[1] = '{"time": "00:00:00.000"}' end
    if not last or (frame - last) / rate > 0.5 then -- (a DVD makes one chapter of two nearer than that)
      chapters[#chapters + 1] = '{"time": "' .. at .. '"' .. (called ~= "" and ', "name": ' .. json(called) or "") .. "}"
      last = frame
    end
  end
  local whole = math.floor(rate + 0.5)
  return '{\n  "version": 1,\n  "disc": {"label": "DISC", "format": "' .. (wide and "bluray" or "dvd") .. '", "standard": "' .. (whole % 25 == 0 and "PAL" or "NTSC")
    .. '", "aspect": "16:9"},\n  "titles": [{"id": "t1", "name": ' .. json(name) .. ', "source": ' .. json("media/" .. video)
    .. (#chapters > 0 and ',\n    "chapters": [\n      ' .. table.concat(chapters, ",\n      ") .. "\n    ]" or "") .. "}]\n}\n"
end

local function main()
  local app = find_resolve()
  local project = app and app:GetProjectManager():GetCurrentProject()
  local timeline = project and project:GetCurrentTimeline()
  if not timeline then return say("Open the timeline first, then choose this again.", "タイムラインを開いてから、もう一度選んでください。") end
  if project:IsRenderingInProgress() then return say("DaVinci Resolve is rendering. Choose this again when it is done.", "書き出しの途中です。終わってから、もう一度選んでください。") end

  local home = os.getenv(WINDOWS and "USERPROFILE" or "HOME") or "."
  local name = timeline:GetName()
  local base = home .. SEP .. (MAC and "Movies" or "Videos") .. SEP .. "oncemore" .. SEP .. file_name(name)
  local folder, n = base, 1
  while exists(folder .. SEP .. "project.oncemore.json") or exists(folder .. SEP .. "media" .. SEP .. ".oncemore") do
    n = n + 1
    folder = base .. " " .. n
  end
  local media = folder .. SEP .. "media"
  make_folder(media)
  local mark = io.open(media .. SEP .. ".oncemore", "wb") -- (this folder is taken, though its render may fail)
  if not mark then return say("This folder cannot be written: " .. media, "このフォルダに書き込めません：" .. media) end
  mark:close()

  project:SetCurrentRenderMode(1)
  if not project:SetRenderSettings({ SelectAllFrames = true, TargetDir = media, CustomName = "video", ExportVideo = true, ExportAudio = true }) then
    return say("DaVinci Resolve did not take the render settings. Choose a format on the Deliver page, then choose this again.", "書き出しの設定ができませんでした。「デリバー」ページで形式を選んでから、もう一度選んでください。")
  end
  local job = project:AddRenderJob()
  if not job or job == "" then return say("DaVinci Resolve did not take the render. Choose a format on the Deliver page, then choose this again.", "書き出しを追加できませんでした。「デリバー」ページで形式を選んでから、もう一度選んでください。") end
  local video
  for _, j in pairs(project:GetRenderJobList() or {}) do
    if type(j) == "table" and j.JobId == job then video = j.OutputFilename end
  end
  if not project:StartRendering(job) then return say("The render did not start. It is in the render queue of the Deliver page.", "書き出しが始まりませんでした。「デリバー」ページのレンダーキューに入っています。") end
  repeat wait(1) until not project:IsRenderingInProgress()

  -- (the words of a job's status are in the language of the program: its percentage is not)
  local done = (project:GetRenderJobStatus(job) or {}).CompletionPercentage
  if tonumber(done) ~= 100 then return say("The render was stopped or failed. Nothing was sent to oncemore.", "書き出しが止まったか、失敗しました。oncemore には送っていません。") end
  if not video or not exists(media .. SEP .. video) then return say("The rendered video was not found in " .. media, "書き出した動画が見つかりません：" .. media) end

  local out = io.open(folder .. SEP .. "project.oncemore.json", "wb")
  if not out then return say("The project cannot be written in " .. folder, "プロジェクトを書き込めません：" .. folder) end
  local wide = (tonumber(timeline:GetSetting("timelineResolutionWidth")) or 1920) >= 1280
  out:write(project_text(name, video, timeline:GetMarkers() or {}, frame_rate(timeline:GetSetting("timelineFrameRate")), wide,
    timeline:GetEndFrame() - timeline:GetStartFrame()))
  out:close()

  if MAC then
    local opened = os.execute("open -b io.github.kajisho5.oncemore " .. shell(folder))
    if opened == true or opened == 0 then return end
    os.execute("open " .. shell(folder))
    return say("The project is ready, but oncemore was not found on this Mac: " .. folder, "プロジェクトはできましたが、この Mac に oncemore が見つかりません：" .. folder)
  end
  os.execute(WINDOWS and 'explorer ' .. shell(folder) or "xdg-open " .. shell(folder) .. " >/dev/null 2>&1 &")
  say("The project is ready. Copy this folder to the Mac with oncemore: " .. folder)
end

local ok, why = pcall(main)
if not ok then say("It stopped: " .. tostring(why), "途中で止まりました：" .. tostring(why)) end

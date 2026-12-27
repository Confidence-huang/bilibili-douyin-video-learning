// Runs only in the dedicated tab. Keep the original media timestamps.
function collect(id, duration) {
    if (window !== top || location.hostname !== "www.youtube.com" ||
        new URL(location.href).searchParams.get("v") !== id) return;
    const state = window.__deskMedia = {tracks: [], error: "", done: false};
    const fail = reason => {state.error = reason;};
    const original = MediaSource.prototype.addSourceBuffer;
    MediaSource.prototype.addSourceBuffer = function(type) {
        const buffer = original.call(this, type);
        if (!/^(audio|video)\/(webm|mp4)/i.test(type)) return buffer;
        const track = {kind: type.split("/")[0], data: [], size: 0};
        state.tracks.push(track);
        const append = buffer.appendBuffer;
        buffer.appendBuffer = function(data) {
            if (!state.error && !state.done) {
                const view = ArrayBuffer.isView(data)
                    ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
                    : new Uint8Array(data);
                track.data.push(view.slice());
                track.size += view.length;
                if (track.size > 192 * 1024 * 1024) fail("limit");
            }
            return append.call(this, data);
        };
        const originalChange = buffer.changeType;
        if (originalChange) buffer.changeType = function(next) {
            if (next !== type) fail("switch");
            return originalChange.call(this, next);
        };
        return buffer;
    };
    document.addEventListener("encrypted", () => fail("protected"), true);
    document.addEventListener("loadedmetadata", e => {
        const v = e.target;
        if (v.tagName !== "VIDEO") return;
        if (v.mediaKeys) return fail("protected");
        if (duration && Number.isFinite(v.duration) && Math.abs(v.duration - duration) > 1)
            return fail("switch");
        v.muted = true;
        v.playbackRate = 5;
    }, true);
}

// Focus only on the requested work. Never use the first <video> (it may be a placeholder).
// Detail query adapted from douyin_browser_fetch.py at 70c887d, see NOTICE.
async function resolvePage(page, job) {
    const {platform,id,part,cid}=job;
    const dy=platform==="dy";
    if (dy ? !/^\d{15,25}$/.test(id) : !/^(BV[a-zA-Z0-9]{10}|av\d+)$/.test(id))
        return {error:"invalid"};
    const url=dy ? "https://www.douyin.com/video/"+id :
        "https://www.bilibili.com/video/"+id+"?p="+Number(part);
    if (job.action==="open" || !(await page.url()).startsWith(url.split("?")[0]))
        await page.goto(url);
    const host=new URL(await page.url()).hostname;
    if (host!==(dy?"www.douyin.com":"www.bilibili.com")) return {wait:true};
    try {
        await page.waitForFunction(dy=>dy ?
            !!document.querySelector("video") :
            !!window.__playinfo__?.data,dy,{timeout:7000});
    } catch {}
    return await page.evaluate(async ({id,dy,cid})=>{
        for (const v of document.querySelectorAll("video")) v.pause();
        if (dy) {
            const params=new URLSearchParams({
                device_platform:"webapp", aid:"6383", channel:"channel_pc_web",
                cookie_enabled:"true",browser_language:"zh-CN", browser_platform:"Win32",
                browser_name:"Chrome",version_code:"170400",aweme_id:id});
            const path="/aweme/v1/web/aweme/detail/?"+params;
            let json;
            try {
                const r=await fetch(path,{credentials:"same-origin",signal:AbortSignal.timeout(12000)});
                if (r.status===429) return {error:"restricted"};
                json=await r.json();
            } catch {return {wait:true};}
            if (["status_self_see","status_delete"].includes(json.filter_detail?.filter_reason))
                return {error:"restricted"};
            const d=json.aweme_detail;
            if (!d || String(d.aweme_id)!==id || !d.video) return {wait:true};
            const {aweme_id,desc,duration,video,is_ads,is_private}=d;
            const {bit_rate,play_addr,download_addr,width,height,is_drm}=video;
            return {detail:{aweme_id,desc,duration,is_ads,is_private,
                video:{bit_rate,play_addr,download_addr,width,height,is_drm,duration:video.duration}}};
        }
        const s=window.__INITIAL_STATE__ || {};
        const data=window.__playinfo__?.data;
        if (String(s.cid)!==cid || !data?.dash) return {wait:true};
        const {timelength,dash,is_preview,is_drm}=data;
        return {data:{timelength,dash,is_preview,is_drm},title:s.videoData?.title||document.title};
    },{id,dy,cid});
}

export async function run(job) {
    const report = obj => console.log("DESK_RESULT " + JSON.stringify(obj));
    const {name, action, id, duration, folder, sequence} = job;
    if (action === "finish") {
        const s = (await listTaskSpaces()).find(x => x.name === name);
        if (s?.ownership === "agent") {
            const task = await useTaskSpace(name);
            await task.finish({keep: []});
        }
        return report({ok: true});
    }
    const task = action === "open" ? await createTaskSpace(name)
        : action === "resume" ? await takeOverTaskSpace(name) : await useTaskSpace(name);
    // A new-tab extension may own p1. Don't touch that extension.
    const page = action === "open" ? await task.newPage() : task.page(job.label);
    if (job.platform) {
        const data = await resolvePage(page,job);
        if (data.wait) await task.handOff();
        else await task.finish({keep:[]});
        return report({...data,label:page.label});
    }
    const target = "https://www.youtube.com/watch?v=" + id;
    if (action === "open" || action === "resume") {
        if (action === "open" || !(await page.url()).startsWith(target)) {
            const {identifier} = await page.cdp("Page.addScriptToEvaluateOnNewDocument", {
                source:"(" + collect.toString() + ")(" + JSON.stringify(id) + ",0)"
            });
            try { await page.goto(target); }
            finally { await page.cdp("Page.removeScriptToEvaluateOnNewDocument",{identifier}); }
        }
        try {
            await page.waitForFunction(() => {
                const v = document.querySelector("video");
                return v?.readyState >= 1 || document.querySelector(".ytp-error");
            }, undefined, {timeout: 10000});
        } catch {}
        const info = await page.evaluate(() => {
            const v = document.querySelector("video");
            const ad = !!document.querySelector(".ad-showing");
            if (!v?.readyState || ad) return {wait: true};
            if (v.mediaKeys || !Number.isFinite(v.duration)) return {error:"protected"};
            v.pause();
            return {attached:!!window.__deskMedia && !window.__deskMedia.error,
                    duration:v.duration, title:document.title.replace(/ - YouTube$/, "")};
        });
        if (info.wait) await task.handOff();
        return report({...info, label:page.label});
    }
    if (action === "start") {
        const {identifier} = await page.cdp("Page.addScriptToEvaluateOnNewDocument", {
            source:"(" + collect.toString() + ")(" + JSON.stringify(id) + "," + duration + ")"
        });
        try { await page.reload(); }
        finally { await page.cdp("Page.removeScriptToEvaluateOnNewDocument",{identifier}); }
    }
    if (!(await page.url()).startsWith(target)) return report({error:"switch"});
    try {
        await page.waitForFunction(() => {
            const s = window.__deskMedia, v = document.querySelector("video");
            return !s || s.error || s.tracks.some(t=>t.size>12*1024*1024) ||
                v?.ended || (v?.buffered.length && v.buffered.end(v.buffered.length-1)>=v.duration-0.08);
        }, undefined, {timeout: 7200});
    } catch {}
    const status = await page.evaluate(({id,duration}) => {
        const s = window.__deskMedia, v = document.querySelector("video");
        if (!s || new URL(location.href).searchParams.get("v") !== id) return {error:"switch"};
        if (s.error) return {error:s.error};
        if (!v?.readyState) return {position:0, parts:[]};
        if (v.mediaKeys) return {error:"protected"};
        if (Math.abs(v.duration-duration)>1 || document.querySelector(".ad-showing"))
            return {error:"switch"};
        if (s.tracks.length>2 || new Set(s.tracks.map(t=>t.kind)).size!==s.tracks.length)
            return {error:"switch"};
        if (v.buffered.length && !s.first) {
            if (v.buffered.start(0)>0.3) return {error:"seek"};
            s.first = true;
        }
        const end = v.buffered.length ? v.buffered.end(0) : v.currentTime;
        s.done = v.ended || end >= duration-0.08;
        if (s.done) {
            v.pause();
            if (s.tracks.length!==2) return {error:"format"};
        } else {
            v.muted = true;
            v.playbackRate = 5;
            if (v.paused) v.play().catch(()=>{});
        }
        const parts = [];
        for (const t of s.tracks) {
            if (!t.size || (!s.done && t.size<4*1024*1024)) continue;
            const url = URL.createObjectURL(new Blob(t.data));
            parts.push({url,kind:t.kind,size:t.size});
            t.size=0;
            t.data=[];
        }
        return {position:end, height:v.videoHeight, done:s.done, parts};
    },{id,duration});
    for (const part of status.parts || []) {
        if (!["video","audio"].includes(part.kind) || !/^blob:https:\/\/www\.youtube\.com\//.test(part.url))
            throw Error("Invalid media fragment");
        const result = await page.fetch(part.url, {
            saveAs:folder + "/" + sequence + "-" + part.kind, timeout:30000
        });
        if (!result.ok) throw Error("Media transfer failed");
        await page.evaluate(url=>URL.revokeObjectURL(url), part.url);
        delete part.url;
    }
    report(status);
}

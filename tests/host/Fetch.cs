using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Denbox.Tests;

/// Card W24: somebody writes and sends in the real window, there is no model, and it comes from huggingface.co by itself. In the middle the connection is cut
/// and comes back, and then the question is answered. Before that, with other data: Cancel holds, also after a restart, until somebody presses the button.
/// engines/window.ps1 starts this, only on GitHub's machine, as an ordinary user with a network:
///     Checks.exe --download <app folder> <folder for the data> <folder for signs> <folder for pictures>
static partial class Checks {
  [DllImport("ntdll.dll")] static extern int NtSuspendProcess(nint process);
  [DllImport("ntdll.dll")] static extern int NtResumeProcess(nint process);

  static int Fetch(string app, string root, string signs, string pictures) {
    var paths = new Paths(Path.GetFullPath(app), root);
    var other = new Paths(Path.GetFullPath(app), root + " 2");
    string[] Models(Paths at) => Directory.Exists(Path.Combine(at.Data, "models")) ? Directory.GetFiles(Path.Combine(at.Data, "models")) : [];
    const string Last = "(steps.at(-1)?.done||0)", Button = "[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('Download and start chatting'))",
                 Watch = "window.steps=[];window.pressed=0;window.was=receive;receive=v=>{if(v.modelProgress)steps.push({...v.modelProgress,at:performance.now()-pressed});was(v)}",
                 Send = "pressed=performance.now();q.value='What is the capital of France? Answer in one word.';q.dispatchEvent(new Event('input',{bubbles:true}));go.click()",
                 Cancel = "[...setupLine.querySelectorAll('button')].find(b=>b.textContent.trim()==='Cancel')", Asked = "waits?.q?.startsWith('What is the capital')===true";
    try {
      foreach (var again in new[] { false, true }) Window(again ? "after a restart Cancel still holds, and the button begins" : "a message begins the download, and Cancel ends it", other, async (window, _) => {
        if (!await Loaded(window)) return;
        Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
        async Task<string> Text(string script) => JsonSerializer.Deserialize<string>(await Run(script)) ?? "";
        async Task<bool> Quiet(string where) {   // nothing comes, and the page says why and what begins it
          await Run("steps.length=0"); await Task.Delay(6000);
          var ok = await Run($"steps.length===0&&!hubState.first&&{Asked}&&setupLine.textContent.includes('You canceled the download')&&!!{Button}") == "true" && Models(other).Length == 0;
          Is(ok, where, await Text("JSON.stringify(steps)+' / '+setupLine.textContent") + " / " + string.Join(", ", Models(other).Select(Path.GetFileName)));
          return ok;
        }
        await Run(Watch);
        if (!await Until(async () => await Run($"!!{Button}") == "true")) { Is(false, "there is a button to press"); return; }
        if (again) { if (!await Quiet("after a restart nothing starts by itself")) return; }
        else Is(!File.Exists(Path.Combine(other.Data, "download.json")) && Models(other).Length == 0, "nothing is downloaded before");
        await Run(again ? $"{Button}.click()" : Send);
        Is(await Wait(120, async () => await Run($"{Last}>5e6&&!!{Cancel}") == "true"), again ? "the button begins it" : "THE MESSAGE BEGINS IT, WITHOUT A PRESS", await Text("setupLine.textContent"));
        // The machine is fast: the whole file can arrive while the picture is saved. So the service stands still until Cancel is pressed.
        var service = Process.GetProcessesByName("python").Single(p => p.MainModule!.FileName.StartsWith(app, StringComparison.OrdinalIgnoreCase));
        NtSuspendProcess(service.Handle);
        if (!again) Photo(window.Handle, Path.Combine(pictures, "getting the model.png"));
        var pressed = await Text($"(b=>{{let s=steps.at(-1)||{{}};b?.click();return (b?'pressed at ':'no button at ')+s.state+' '+s.done}})({Cancel})");
        NtResumeProcess(service.Handle);
        Is(await Wait(20, async () => await Run($"!hubState.first&&!!{Button}") == "true" && Models(other).Length == 0), "Cancel ends it, and nothing of the file is left", pressed + " " + string.Join(", ", Models(other).Select(Path.GetFileName)));
        await Quiet("nothing starts again by itself, and the question still stands there");
        if (!again) Photo(window.Handle, Path.Combine(pictures, "canceled.png"));
      });
      Window("a message gets the model and then its answer", paths, async (window, _) => {
        if (!await Loaded(window)) return;
        Task<string> Run(string script) => window.View.CoreWebView2.ExecuteScriptAsync(script);
        async Task<string> Text(string script) => JsonSerializer.Deserialize<string>(await Run(script)) ?? "";
        async Task<long> Number(string script) => long.TryParse(await Run($"Math.round({script})"), out var n) ? n : -1;
        async Task<bool> Sign(string name) { File.WriteAllText(Path.Combine(signs, name), ""); return await Wait(60, () => Task.FromResult(File.Exists(Path.Combine(signs, name + " done")))); }
        void Shot(string name) => Photo(window.Handle, Path.Combine(pictures, name + ".png"));
        await Run(Watch);
        if (!await Until(async () => await Run($"!!{Button}") == "true")) { Is(false, "the page says what it would download"); return; }
        Shot("before");
        await Run(Send);
        // The machine is fast. So the service stands still while the connection is cut, and nothing arrives meanwhile.
        if (!await Wait(120, async () => await Number(Last) > 20_000_000)) { Is(false, "the download begins", await Text("setupLine.textContent+' / '+JSON.stringify(steps.at(-1)||0)")); return; }
        var service = Process.GetProcessesByName("python").Single(p => p.MainModule!.FileName.StartsWith(app, StringComparison.OrdinalIgnoreCase));
        NtSuspendProcess(service.Handle);
        var cut = await Sign("cut");
        NtResumeProcess(service.Handle);
        Is(cut && await Wait(90, async () => await Run("!!steps.at(-1)?.lost") == "true"), "the connection is cut in the middle, and the page says so", await Text("JSON.stringify(steps.at(-1)||0)"));
        var had = await Number(Last);
        Is(had > 20_000_000 && had < await Number("steps.at(-1).total"), "a part of the file is here", had);
        await Task.Delay(500); Shot("no connection");
        await Task.Delay(3000);
        Is(await Number(Last) == had && await Run("steps.at(-1).state") == "\"DOWNLOADING\"", "it waits, and nothing is lost", await Number(Last));
        await Run("steps.length=0");
        Is(await Sign("mend") && await Wait(120, async () => await Run("steps.some(s=>s.state==='DOWNLOADING'&&!s.lost)") == "true"), "the connection is back, and it goes on by itself");
        Is(await Number("Math.min(...steps.filter(s=>s.state==='DOWNLOADING').map(s=>s.done))") >= had, "from the bytes that are here");
        Is(await Wait(480, async () => await Run("['READY','FAILED'].includes(steps.at(-1)?.state)") == "true") && await Text("steps.at(-1).state") == "READY", "EVERY BYTE IS CHECKED, THE MODEL GIVES ITS TEST ANSWER, AND IT IS READY WITHOUT ANOTHER PRESS", await Text("steps.filter((s,i)=>!i||s.state!==steps[i-1].state).map(s=>s.state+' '+Math.round(s.at/1000)+' s '+(s.message||'')).join(', ')"));
        Is(await Until(async () => (await Text("statusText.textContent")).Contains("On this PC")), "the line below the message box names the model", await Text("statusText.textContent"));
        Shot("ready");
        Is(Engines() is [var one] && Boxed(one.Id) == 1, "its engine stays loaded, in the container");
        var start = With(Net48.Start(paths.Python, "-I", "-S", "-B", "-X", "utf8", Path.Combine(AppContext.BaseDirectory, "alone.py"), app));
        using var alone = Process.Start(start)!;
        var said = await alone.StandardOutput.ReadToEndAsync(); alone.WaitForExit();
        Is(said.Contains("outside: reached") && said.Contains("inside: refused 10013"), "THE NETWORK IS OPEN FOR THE APP AND CLOSED IN THE CONTAINER OF THE ENGINE", said.Replace("\r\n", " "));
        var clock = Stopwatch.StartNew();
        Is(await Wait(120, async () => await Run("rows.length===1&&rows[0][2]!==null&&!busy&&!waits") == "true") && !(await Text("rows[0][2]")).Contains("Could not finish"), "THE QUESTION THAT WAITED IS ANSWERED, AND NOBODY PRESSED ANYTHING", $"{await Text("rows.length?rows.at(-1)[2]||'':''")} at most {clock.ElapsedMilliseconds} ms after the last look");
        Shot("first answer");
      });
      Is(Within(20, () => Engines().Length == 0) && !File.Exists(Record(paths)), "closed: no engine is left, and no record of changed rights");
      Is(!File.Exists(Path.Combine(paths.Data, "download.json")) && Directory.GetFiles(Path.Combine(paths.Data, "models")).Length == 1, "only the model is left of the download");
    }
    finally { Console.WriteLine("the log of the app\n" + string.Join("\n", LogLines(paths.LogFile))); }
    Console.WriteLine(bad == 0 ? "All points passed" : $"{bad} point(s) failed");
    return bad == 0 ? 0 : 1;
  }
}

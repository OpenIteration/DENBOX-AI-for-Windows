using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Denbox;

/// A refused message. Code is the same word as in service/contract.py.
sealed class Fault(string code) : Exception(code) { public string Code => Message; }

enum Owner { Service, Host, Picked }

/// The rules of contracts/bridge.json, on the C# side. contracts/cases.json tests this and service/contract.py.
sealed class Contract {
  const long Top = (1L << 53) - 1;
  static readonly UTF8Encoding Utf8 = new(false, true);
  static readonly JsonSerializerOptions Plain = new() { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };   // never put into HTML; keeps other alphabets short
  public int Version { get; }
  public int PageBytes { get; }
  public int LineBytes { get; }
  public int AnswerBytes { get; }
  readonly int depth, list;
  readonly Dictionary<string, (Owner By, Dictionary<string, string> Fields)> actions = [];
  readonly HashSet<string> unavailable = [], latest = [], several = [];
  readonly int askBytes, saidBytes;
  readonly Dictionary<string, Dictionary<string, string>> steps, requests, answers, events;
  readonly Dictionary<string, HashSet<string>[]> needs;
  readonly Dictionary<string, string> window, line;
  readonly HashSet<string> keys, buttons, why;

  public Contract() {
    using var stream = typeof(Contract).Assembly.GetManifestResourceStream("bridge.json")!;
    using var rules = JsonDocument.Parse(stream);
    var root = rules.RootElement; var limits = root.GetProperty("limits");
    Version = root.GetProperty("version").GetInt32();
    PageBytes = limits.GetProperty("page_bytes").GetInt32(); LineBytes = limits.GetProperty("line_bytes").GetInt32(); AnswerBytes = limits.GetProperty("answer_bytes").GetInt32();
    depth = limits.GetProperty("depth").GetInt32(); list = limits.GetProperty("list").GetInt32();
    foreach (var (part, by) in new[] { ("service", Owner.Service), ("host", Owner.Host), ("picked", Owner.Picked) })
      foreach (var action in root.GetProperty(part).EnumerateObject())
        actions[action.Name] = (by, action.Value.EnumerateObject().ToDictionary(f => f.Name, f => f.Value.GetString()!));
    foreach (var name in root.GetProperty("latest").EnumerateArray()) latest.Add(name.GetString()!);
    foreach (var name in root.GetProperty("several").EnumerateArray()) several.Add(name.GetString()!);
    foreach (var name in root.GetProperty("unavailable").EnumerateArray()) unavailable.Add(name.GetString()!);
    static Dictionary<string, string> Form(JsonElement e) => e.EnumerateObject().ToDictionary(f => f.Name, f => f.Value.GetString()!);
    static Dictionary<string, Dictionary<string, string>> Forms(JsonElement e) => e.EnumerateObject().ToDictionary(f => f.Name, f => Form(f.Value));
    static HashSet<string> Names(JsonElement e) => [.. e.EnumerateArray().Select(x => x.GetString()!)];
    var game = root.GetProperty("game");
    askBytes = game.GetProperty("ask_bytes").GetInt32(); saidBytes = game.GetProperty("said_bytes").GetInt32();
    steps = Forms(root.GetProperty("steps")); requests = Forms(game.GetProperty("requests")); answers = Forms(game.GetProperty("answers")); events = Forms(game.GetProperty("events"));
    needs = game.GetProperty("needs").EnumerateObject().ToDictionary(k => k.Name, k => k.Value.EnumerateArray().Select(Names).ToArray());
    window = Form(game.GetProperty("window")); line = Form(game.GetProperty("line"));
    keys = Names(game.GetProperty("keys")); buttons = Names(game.GetProperty("buttons")); why = Names(game.GetProperty("why"));
  }

  /// One JSON object: no double names, no comments, no half characters, not too deep.
  JsonElement Parse(byte[] raw, int limit) {
    if (raw.Length > limit) throw new Fault("too_large");
    JsonElement value;
    try {
      Utf8.GetCharCount(raw);
      using var document = JsonDocument.Parse(raw, new JsonDocumentOptions { MaxDepth = depth, AllowDuplicateProperties = false });
      Whole(document.RootElement);
      value = document.RootElement.Clone();
    }
    catch (Exception e) when (e is JsonException or InvalidOperationException or ArgumentException) { throw new Fault("not_json"); }
    return value.ValueKind == JsonValueKind.Object ? value : throw new Fault("not_object");
  }

  /// Reads every text once: GetString refuses half of a character pair, which the database could not store.
  static void Whole(JsonElement e) {
    if (e.ValueKind == JsonValueKind.String) e.GetString();
    else if (e.ValueKind == JsonValueKind.Array) foreach (var x in e.EnumerateArray()) Whole(x);
    else if (e.ValueKind == JsonValueKind.Object) foreach (var p in e.EnumerateObject()) { _ = p.Name; Whole(p.Value); }
  }

  static bool IsWhole(JsonElement e, long least) => e.ValueKind == JsonValueKind.Number && e.TryGetInt64(out var n) && n >= least && n <= Top;

  bool Fits(string kind, JsonElement e) => kind switch {
    "id" => IsWhole(e, 0),
    "int" => IsWhole(e, -Top),
    "text" => e.ValueKind == JsonValueKind.String,
    "flag" => e.ValueKind is JsonValueKind.True or JsonValueKind.False,
    "value" => e.ValueKind is JsonValueKind.String or JsonValueKind.Number or JsonValueKind.True or JsonValueKind.False,
    "ids" => e.ValueKind == JsonValueKind.Array && e.GetArrayLength() <= list && e.EnumerateArray().All(x => IsWhole(x, 0)),
    "texts" => e.ValueKind == JsonValueKind.Array && e.GetArrayLength() <= list && e.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String),
    _ => false
  };

  /// Checks a message of the page and says who does it. What Windows cannot do yet goes to the service, which answers honestly.
  public (string Action, Owner By, JsonElement Body) Page(string text) {
    if (text.Length > PageBytes) throw new Fault("too_large");
    byte[] raw;
    try { raw = Utf8.GetBytes(text); } catch (EncoderFallbackException) { throw new Fault("not_json"); }
    var body = Parse(raw, PageBytes);
    if (!body.TryGetProperty("action", out var a) || a.ValueKind != JsonValueKind.String) throw new Fault("unknown_action");
    var action = a.GetString()!;
    if (unavailable.Contains(action)) return (action, Owner.Service, body);
    if (!actions.TryGetValue(action, out var rule)) throw new Fault("unknown_action");
    foreach (var p in body.EnumerateObject()) if (p.Name != "action" && !rule.Fields.ContainsKey(p.Name)) throw new Fault("field");
    foreach (var (name, kind) in rule.Fields) {
      if (!body.TryGetProperty(name, out var value) || value.ValueKind == JsonValueKind.Null) { if (!kind.EndsWith("?", StringComparison.Ordinal)) throw new Fault("field"); }
      else if (!Fits(kind.TrimEnd('?'), value)) throw new Fault("field");
    }
    return (action, rule.By, body);
  }

  /// One line for the service, with its line end.
  public byte[] Request(long id, JsonElement body) {
    var raw = JsonSerializer.SerializeToUtf8Bytes(new { v = Version, type = "request", id, body }, Plain);
    if (raw.Length > LineBytes) throw new Fault("too_large");
    return [.. raw, (byte)'\n'];
  }

  /// Whether the person may pick more than one file for this action.
  public bool Several(string action) => several.Contains(action);

  /// The message with what the person picked in a window of Windows. The page itself cannot name a path.
  public JsonElement Picked(string action, JsonElement body, string[] paths) {
    var made = System.Text.Json.Nodes.JsonObject.Create(body)!;
    if (Several(action)) made["paths"] = JsonSerializer.SerializeToNode(paths);
    else made["path"] = paths[0];
    return JsonSerializer.SerializeToElement(made);
  }

  /// The message with what only the host knows, see "added" in contracts/bridge.json.
  public JsonElement Added(JsonElement body, params (string Name, string Value)[] more) {
    var made = System.Text.Json.Nodes.JsonObject.Create(body)!;
    foreach (var (name, value) in more) made[name] = value;
    return JsonSerializer.SerializeToElement(made);
  }

  /// Whether a new request of this action makes the ones before it useless.
  public bool Latest(string action) => latest.Contains(action);

  /// The line that cancels a request. That request still gets its one answer.
  public byte[] Cancel(long id) => [.. JsonSerializer.SerializeToUtf8Bytes(new { v = Version, type = "cancel", id }, Plain), (byte)'\n'];

  /// One line from the service: its type, the number of the request (0 for none, as in a step of an answer), what the page gets, and a fault's code.
  public (string Type, long Id, JsonElement[] Pages, string? Code) Answer(byte[] raw) {
    var x = Parse(raw, AnswerBytes);
    if (!x.TryGetProperty("v", out var v) || !IsWhole(v, 0) || v.GetInt64() != Version) throw new Fault("version");
    var type = x.TryGetProperty("type", out var t) && t.ValueKind == JsonValueKind.String ? t.GetString()! : "";
    string[] parts = type switch { "ready" => ["python"], "reply" => ["id", "pages"], "step" => ["pages"], "fault" => ["id", "code"], _ => throw new Fault("type") };
    if (x.EnumerateObject().Count() != parts.Length + 2 || !parts.All(p => x.TryGetProperty(p, out _))) throw new Fault("type");
    if (type == "ready") {
      if (x.GetProperty("python").ValueKind != JsonValueKind.String) throw new Fault("field");
      return (type, 0, [], null);
    }
    var number = 0L;
    if (type != "step") {
      var id = x.GetProperty("id");
      if (!IsWhole(id, 1) && !(type == "fault" && id.ValueKind == JsonValueKind.Null)) throw new Fault("id");
      if (id.ValueKind != JsonValueKind.Null) number = id.GetInt64();
    }
    if (type == "fault") {
      var code = x.GetProperty("code");
      if (code.ValueKind != JsonValueKind.String) throw new Fault("field");
      return (type, number, [], code.GetString());
    }
    var pages = x.GetProperty("pages");
    if (pages.ValueKind != JsonValueKind.Array || pages.EnumerateArray().Any(p => p.ValueKind != JsonValueKind.Object)) throw new Fault("field");
    return (type, number, [.. pages.EnumerateArray()], null);
  }

  // ---- games (about_steps and about_game in contracts/bridge.json; service/contract.py does the same)

  /// A line for the service, short also in other alphabets.
  public static string Text(object said) => JsonSerializer.Serialize(said, Plain);

  static byte[] Bytes(string text) { try { return Utf8.GetBytes(text); } catch (EncoderFallbackException) { throw new Fault("not_json"); } }

  /// Whether a step of the service is about a game, and then what it says. Such a step is for the host and never for the page.
  public (string Name, long Link, string Line)? Step(JsonElement[] pages) {
    if (!pages.Any(p => p.EnumerateObject().Any(x => steps.ContainsKey(x.Name)))) return null;
    if (pages.Length != 1 || pages[0].EnumerateObject().Count() != 1) throw new Fault("field");
    var step = pages[0].EnumerateObject().First();
    var form = steps[step.Name];
    if (step.Value.ValueKind != JsonValueKind.Object || step.Value.EnumerateObject().Count() != form.Count || !form.All(f => step.Value.TryGetProperty(f.Key, out var x) && Fits(f.Value, x))) throw new Fault("field");
    return (step.Name, step.Value.GetProperty("link").GetInt64(), step.Value.TryGetProperty("line", out var text) ? text.GetString()! : "");
  }

  /// One request about a game: its number, its name and its fields. The name is "" when it does not fit, and the number then 0 when there is none.
  public (long Id, string Op, JsonElement Q) GameAsk(string text) {
    var id = 0L;
    try {
      var x = Parse(Bytes(text), askBytes);
      if (x.TryGetProperty("id", out var n) && IsWhole(n, 1)) id = n.GetInt64();
      if (id == 0 || !x.TryGetProperty("op", out var o) || o.ValueKind != JsonValueKind.String || o.GetString() is not { } op || !requests.TryGetValue(op, out var form) || !Right(x, form, "id", "op")) return (id, "", default);
      if (op == "act") {
        HashSet<string> given = [.. x.EnumerateObject().Select(p => p.Name).Except(["id", "op", "lease", "revision", "seq", "basis", "basis_ns", "kind"])];
        var need = needs[x.GetProperty("kind").GetString()!];
        if (!need[0].IsSubsetOf(given) || !given.IsSubsetOf(need[1])) return (id, "", default);
        if (x.TryGetProperty("key", out var key) && key.GetString() is { } name && !keys.Contains(name) && !buttons.Contains(name)) return (id, "", default);
      }
      return (id, op, x);
    }
    catch (Fault) { return (id, "", default); }
  }

  /// One line of the host about a game, before it goes out: an event, a refusal, or an answer that fits one of the forms.
  public JsonElement GameSaid(string text) {
    var x = Parse(Bytes(text), saidBytes);
    if (x.TryGetProperty("event", out var e)) return e.ValueKind == JsonValueKind.String && events.TryGetValue(e.GetString()!, out var form) && Right(x, form, "event") ? x : throw new Fault("field");
    if (!x.TryGetProperty("id", out var id) || !IsWhole(id, 0)) throw new Fault("field");
    if (x.TryGetProperty("refused", out var no))
      return no.ValueKind == JsonValueKind.String && why.Contains(no.GetString()!) && x.EnumerateObject().All(p => p.Name is "id" or "refused" or "last") && (!x.TryGetProperty("last", out var last) || Suits("t 40", last)) ? x : throw new Fault("field");
    return answers.Values.Any(f => Right(x, f, "id")) ? x : throw new Fault("field");
  }

  /// Whether an object has exactly the fields of a form, beside those that are named here.
  bool Right(JsonElement x, Dictionary<string, string> form, params string[] beside) =>
    x.ValueKind == JsonValueKind.Object && x.EnumerateObject().All(p => form.ContainsKey(p.Name) || Array.IndexOf(beside, p.Name) >= 0) && form.All(f => x.TryGetProperty(f.Key, out var v) ? Suits(f.Value, v) : f.Value.EndsWith("?", StringComparison.Ordinal));

  static bool Between(JsonElement e, double least, double most) => e.ValueKind == JsonValueKind.Number && e.TryGetDouble(out var n) && n >= least && n <= most;
  /// How long a text is, counted as Python does: a pair of halves is one character.
  static int Long(string s) => s.Length - s.Count(char.IsLowSurrogate);
  static bool All(JsonElement e, int most, Func<string, bool> ok) {
    if (e.ValueKind != JsonValueKind.Array || e.GetArrayLength() > most || e.EnumerateArray().Any(x => x.ValueKind != JsonValueKind.String)) return false;
    string[] all = [.. e.EnumerateArray().Select(x => x.GetString()!)];
    return all.Distinct().Count() == all.Length && all.All(ok);
  }

  /// Whether one field is what the word in the form says. The words are explained in contracts/bridge.json, about_game.
  bool Suits(string rule, JsonElement e) {
    var r = rule.Split(' ');
    double Number(int at) => double.Parse(r[at], System.Globalization.CultureInfo.InvariantCulture);
    bool Key(string name) => keys.Contains(name);
    switch (r[0]) {
      case "i": return e.ValueKind == JsonValueKind.Number && e.TryGetInt64(out var n) && n >= long.Parse(r[1], System.Globalization.CultureInfo.InvariantCulture) && n <= long.Parse(r[2], System.Globalization.CultureInfo.InvariantCulture);
      case "n": return Between(e, Number(1), Number(2));
      case "near": return Between(e, -.05, 1.05);
      case "b": return e.ValueKind is JsonValueKind.True or JsonValueKind.False;
      case "t" or "any": return e.ValueKind == JsonValueKind.String && e.GetString() is { } t && Long(t) <= Number(1) && (r[0] == "any" || !t.Any(c => c < 32 || c == 127));
      case "w": return e.ValueKind == JsonValueKind.String && Array.IndexOf(r[1].Split('|'), e.GetString()!) >= 0;
      case "box": return e.ValueKind == JsonValueKind.Array && e.GetArrayLength() == 4 && e.EnumerateArray().All(x => x.ValueKind == JsonValueKind.Number && x.TryGetInt64(out var side) && Math.Abs(side) < 1_000_000);
      case "png": return e.ValueKind == JsonValueKind.String && e.GetString() is { Length: <= 1_400_000 } png && png.StartsWith("iVBORw0KGgo", StringComparison.Ordinal) && png.Length % 4 == 0;
      case "windows": return e.ValueKind == JsonValueKind.Array && e.GetArrayLength() <= 200 && e.EnumerateArray().All(x => Right(x, window));
      case "lines": return e.ValueKind == JsonValueKind.Array && e.GetArrayLength() <= 200 && e.EnumerateArray().All(x => Right(x, line));
      case "R":
        return e.ValueKind == JsonValueKind.Array && e.GetArrayLength() > 0 && e.GetArrayLength() <= Number(1)
          && e.EnumerateArray().All(p => p.ValueKind == JsonValueKind.Array && p.GetArrayLength() == 4 && p.EnumerateArray().All(v => Between(v, 0, 1)) && p[2].GetDouble() > .004 && p[3].GetDouble() > .004);
      case "K": return All(e, (int)Number(1), Key);
      case "N": return All(e, int.MaxValue, name => Key(name) || buttons.Contains(name) || name == "another key");
      case "W": return All(e, int.MaxValue, name => Array.IndexOf(r[1].Split('|'), name) >= 0);
      case "L": return All(e, (int)Number(1), name => Regex.IsMatch(name, @"\A[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*\z"));
      default: return false;
    }
  }
}

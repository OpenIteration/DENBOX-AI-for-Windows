using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;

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

  public JsonElement Added(JsonElement body, string name, string[] texts) {
    var made = System.Text.Json.Nodes.JsonObject.Create(body)!;
    made[name] = JsonSerializer.SerializeToNode(texts);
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
}

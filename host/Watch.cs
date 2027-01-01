namespace Denbox;

/// What the window does next about its service.
enum Look { Rest, Nothing, Ask, Tell, End }

/// Notices a service that does its work no longer: a program that has ended is seen at once (Service.Ended), one that hangs is not. The window asks it now and then, only while something is on its way.
/// A model that is slow or stuck is not looked at here: the first thread of the service answers all the same, and service/replywin.py has a timer for the model. So the two never see the same trouble.
/// Ending the service is all that this can do. Starting it again is done by MainWindow.Ended, with its one budget. No clock and no window in here, so that the checks can play it; service tests play it in tests/replyplay.py.
sealed class Watch {
  internal const int Every = 2000, Slow = 10_000, Stop = 25_000, Gone = 60_000, Long = 600_000;
  /// These are done in a moment. With anything else open, as an import or a copy of all chats, the service may be busy for minutes, and is not ended in the middle of it. An empty name is a request that was cancelled.
  static readonly HashSet<string> Quick = ["", "beat", "ask", "askStatus", "snapshot", "undrawn", "replyDo", "unsent", "stop", "seen", "engine", "chosen", "select", "typing", "draft", "unwait", "pref", "feedback"];
  long looked = -1, since;
  bool told;

  /// now: milliseconds that only go forward. heard: when the last line of the service came. open: what it has not answered yet. answering: whether an answer is being written.
  public Look Next(long now, long heard, IReadOnlyList<string> open, bool answering) {
    if (open.Count == 0 && !answering) { looked = -1; told = false; return Look.Rest; }
    if (looked < 0 || now - looked > 5 * Every) since = now;   // it begins, or the PC slept: that time is not silence
    looked = now;
    if (heard > since) { since = heard; told = false; }
    var quiet = now - since;
    if (!open.Contains("beat")) return quiet >= Every ? Look.Ask : Look.Nothing;
    if (quiet >= (!open.All(Quick.Contains) ? Long : open.Contains("stop") ? Stop : Gone)) { looked = -1; return Look.End; }
    if (quiet < Slow || told) return Look.Nothing;
    told = true;
    return Look.Tell;
  }
}

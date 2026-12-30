using System.Text.Json;
using System.Text.Json.Nodes;
using Keel.Ai;

namespace Proofline.Keel.Tests;

/// <summary>
/// Proofline checks Keel's tool calls with a Python port of Keel's validator. Both languages answer to the same
/// recorded files: pytest replays them against the port, and these tests replay them against the original.
/// If either side changes its mind, its own suite fails.
/// </summary>
public class ContractTests
{
    private static string Data(string name) => Path.Combine(AppContext.BaseDirectory, "data", name);

    private static IEnumerable<JsonElement> Lines(string name)
        => File.ReadLines(Data(name)).Where(line => line.Length > 0).Select(line => JsonDocument.Parse(line).RootElement);

    private static string Verdict(ValidationResult result) => result.Ok ? "ok" : result.DenyCode!;

    private static string Recorded(JsonElement row) => row.GetProperty("ok").GetBoolean() ? "ok" : row.GetProperty("code").GetString()!;

    public static TheoryData<string> Tools()
        => [.. Lines("keel_validator.jsonl").Select(row => row.GetProperty("tool").GetString()!).Distinct()];

    [Theory]
    [MemberData(nameof(Tools))]
    public void Keel_still_gives_every_recorded_verdict(string tool)
    {
        var changed = Lines("keel_validator.jsonl")
            .Where(row => row.GetProperty("tool").GetString() == tool)
            .Select(row => (args: row.GetProperty("args"), was: Recorded(row)))
            .Select(row => (row.args, row.was, now: Verdict(ToolValidator.Validate(tool, row.args))))
            .Where(row => row.was != row.now)
            .Select(row => $"{row.args.GetRawText()}: recorded {row.was}, now {row.now}");
        Assert.Empty(changed);
    }

    [Fact]
    public void Keel_still_reads_unusual_spellings_as_recorded()
    {
        var changed = Lines("keel_spellings.jsonl").Select(row =>
        {
            using var args = JsonDocument.Parse(row.GetProperty("args").GetString()!);     // kept as text: 5 and 5.0 differ
            var now = Verdict(ToolValidator.Validate(row.GetProperty("tool").GetString()!, args.RootElement));
            return now == Recorded(row) ? null : $"{args.RootElement.GetRawText()}: recorded {Recorded(row)}, now {now}";
        });
        Assert.Empty(changed.OfType<string>());
    }

    [Fact]
    public void The_catalog_the_checks_use_is_the_one_Keel_publishes()
    {
        var used = JsonNode.Parse(File.ReadAllText(Data("keel_catalog.json")))!.AsArray();
        Assert.Equal(ToolCatalog.All.Count, used.Count);
        foreach (var (tool, copy) in ToolCatalog.All.Zip(used))
        {
            var schema = tool.ToJsonSchema();
            schema["kind"] = tool.Kind.ToString();
            schema["category"] = tool.Category;
            Assert.True(JsonNode.DeepEquals(schema, copy), $"{tool.Name} differs from the exported catalog");
        }
    }

    [Fact]
    public void Every_expected_call_of_the_evaluation_is_one_Keel_would_run()
    {
        using var fixture = JsonDocument.Parse(File.ReadAllText(Data("tool-selection-v2.json")));
        var calls = fixture.RootElement.GetProperty("cases").EnumerateArray()
            .Where(c => c.TryGetProperty("tool", out var tool) && tool.ValueKind == JsonValueKind.String).ToList();
        Assert.NotEmpty(calls);
        var refused = calls
            .Select(c => (id: c.GetProperty("id").GetString(), verdict: Verdict(ToolValidator.Validate(c.GetProperty("tool").GetString()!, c.GetProperty("args")))))
            .Where(c => c.verdict != "ok");
        Assert.Empty(refused);
    }

    /// <summary>
    /// Found while porting. Keel's comment promises to refuse rather than coerce, but a date argument written as a
    /// moment is accepted and its time of day dropped. The port mirrors it; this test reports the day Keel changes it.
    /// </summary>
    [Fact]
    public void A_moment_given_for_a_date_loses_its_time_of_day()
    {
        var tool = ToolCatalog.All.First(t => t.Args.Any(a => a.Kind == ArgKind.Date));
        var date = tool.Args.First(a => a.Kind == ArgKind.Date).Name;
        var row = Lines("keel_validator.jsonl").First(r => r.GetProperty("tool").GetString() == tool.Name && r.GetProperty("ok").GetBoolean());
        var args = JsonNode.Parse(row.GetProperty("args").GetRawText())!.AsObject();
        args[date] = "2026-03-10T23:30:00";
        using var call = JsonDocument.Parse(args.ToJsonString());

        var result = ToolValidator.Validate(tool.Name, call.RootElement);

        Assert.True(result.Ok);
        Assert.Equal(new DateOnly(2026, 3, 10), result.Arguments![date]);
    }
}

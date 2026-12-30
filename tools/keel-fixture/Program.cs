using System.Text.Json;
using System.Text.Json.Nodes;
using Keel.Ai;

// keel-fixture catalog            prints the tool schemas and kinds as JSON
// keel-fixture validate           reads {"tool","args"} lines, prints one verdict per line
switch (args.FirstOrDefault())
{
    case "catalog":
        var tools = new JsonArray();
        foreach (var tool in ToolCatalog.All)
        {
            var schema = tool.ToJsonSchema();
            schema["kind"] = tool.Kind.ToString();
            schema["category"] = tool.Category;
            tools.Add(schema);
        }
        Console.WriteLine(tools.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
        return 0;

    case "validate":
        while (Console.ReadLine() is { } line)
        {
            if (string.IsNullOrWhiteSpace(line)) continue;
            using var doc = JsonDocument.Parse(line);
            var result = ToolValidator.Validate(
                doc.RootElement.GetProperty("tool").GetString()!, doc.RootElement.GetProperty("args"));
            Console.WriteLine(JsonSerializer.Serialize(new { ok = result.Ok, code = result.DenyCode }));
        }
        return 0;

    default:
        Console.Error.WriteLine("usage: keel-fixture catalog | validate");
        return 2;
}

using System.Globalization;
using System.Net.Http.Json;

namespace MockEdgeService;

public class Worker : BackgroundService
{
    private readonly ILogger<Worker> _logger;
    private readonly string _csvFilePath = "dataset.csv";

    public Worker(ILogger<Worker> logger)
    {
        _logger = logger;
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        _logger.LogInformation("Universal Edge Telemetry started at: {time}", DateTimeOffset.Now);
        using var client = new HttpClient();

        while (!stoppingToken.IsCancellationRequested)
        {
            if (!File.Exists(_csvFilePath))
            {
                _logger.LogWarning("Dataset {file} not found.", _csvFilePath);
                await Task.Delay(5000, stoppingToken);
                continue;
            }

            using var reader = new StreamReader(_csvFilePath);
            
            // 1. DYNAMIC HEADER PARSING
            // Read the first line to get our column names
            var headerLine = await reader.ReadLineAsync(stoppingToken);
            if (string.IsNullOrWhiteSpace(headerLine)) continue;
            
            // Standardize all headers to UPPERCASE so we can search them easily later
            var headers = headerLine.Split(',').Select(h => h.Trim().ToUpperInvariant()).ToArray();
            _logger.LogInformation("Universal Parser locked onto {count} telemetry sensors.", headers.Length);

            while (await reader.ReadLineAsync(stoppingToken) is { } line)
            {
                var data = line.Split(',');
                
                // Skip rows that are broken or missing columns
                if (data.Length != headers.Length) continue; 

                // 2. BUILD THE DYNAMIC DICTIONARY
                var payload = new Dictionary<string, object>();
                
                for (int i = 0; i < headers.Length; i++)
                {
                    // Try to parse as a number for the dashboard. If it fails (like a Timestamp), leave it as text.
                    if (double.TryParse(data[i], CultureInfo.InvariantCulture, out double num))
                    {
                        payload[headers[i]] = num;
                    }
                    else
                    {
                        payload[headers[i]] = data[i];
                    }
                }

                // 3. BLAST THE FULL DICTIONARY TO PYTHON
                try 
                {
                    await client.PostAsJsonAsync("http://host.docker.internal:8000/ingest", payload, stoppingToken);
                }
                catch (Exception) { /* Fail silently if Python is offline */ }

                await Task.Delay(100, stoppingToken); 
            }
            
            _logger.LogInformation("End of dataset. Looping stream.");
            await Task.Delay(1000, stoppingToken);
        }
    }
}
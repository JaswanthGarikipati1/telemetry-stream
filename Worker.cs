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
        _logger.LogInformation("Edge Telemetry Service started at: {time}", DateTimeOffset.Now);

        while (!stoppingToken.IsCancellationRequested)
        {
            if (!File.Exists(_csvFilePath))
            {
                _logger.LogWarning("Dataset {file} not found. Ensure it is in the working directory.", _csvFilePath);
                await Task.Delay(5000, stoppingToken);
                continue;
            }

            using var reader = new StreamReader(_csvFilePath);
            bool isHeader = true;

            while (await reader.ReadLineAsync(stoppingToken) is { } line)
            {
                if (isHeader)
                {
                    isHeader = false;
                    continue;
                }

                var data = line.Split(',');
                
                // As long as we have at least 5 columns, we can extract our core metrics
                if (data.Length >= 5)
                {
                    // Using TryParse ensures the app never crashes if a sensor drops a frame or sends a blank value
                    var payload = new
                    {
                        Timestamp = data[0],
                        RPM = double.TryParse(data[1], CultureInfo.InvariantCulture, out var rpm) ? rpm : 0,
                        Speed = double.TryParse(data[2], CultureInfo.InvariantCulture, out var speed) ? speed : 0,
                        Throttle = double.TryParse(data[3], CultureInfo.InvariantCulture, out var throttle) ? throttle : 0,
                        MAF = double.TryParse(data[4], CultureInfo.InvariantCulture, out var maf) ? maf : 0
                    };

                    // _logger.LogInformation("Telemetry - Time: {time} | RPM: {rpm:F1} | Speed: {speed:F1} | Throttle: {throttle:F1}% | MAF: {maf:F2} g/s", 
                    //     payload.Timestamp, payload.RPM, payload.Speed, payload.Throttle, payload.MAF);
                    using var client = new HttpClient();

                    await client.PostAsJsonAsync("http://host.docker.internal:8000/ingest", payload);

                    Console.WriteLine($"Sent RPM: {payload.RPM} to python brain...");
                }

                // Simulate the real-time polling rate of an ELM327 adapter
                await Task.Delay(100, stoppingToken); 
            }
            
            _logger.LogInformation("End of dataset reached. Looping telemetry stream.");
            // Brief pause before restarting the file
            await Task.Delay(1000, stoppingToken);
        }
    }
}
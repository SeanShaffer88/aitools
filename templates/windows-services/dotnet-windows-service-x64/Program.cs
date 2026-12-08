using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

var builder = Host.CreateApplicationBuilder(args);
builder.Services.AddWindowsService(o => o.ServiceName = "AitoolsWorkerX64");
builder.Services.AddHostedService<Worker>();
await builder.Build().RunAsync();

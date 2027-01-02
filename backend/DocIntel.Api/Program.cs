using DocIntel.Api.Services;
using Microsoft.OpenApi.Models;
using Npgsql;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddControllers();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen(options =>
    options.SwaggerDoc("v1", new OpenApiInfo { Title = "DocIntel API", Version = "v1" }));
builder.Services.AddSingleton(_ =>
{
    var connection = builder.Configuration["ConnectionStrings:Postgres"]
        ?? throw new InvalidOperationException("ConnectionStrings:Postgres must be configured.");
    return NpgsqlDataSource.Create(connection);
});
builder.Services.AddSingleton<DocumentService>();
builder.Services.AddCors(options =>
{
    var origins = builder.Configuration.GetSection("AllowedOrigins").Get<string[]>()
        ?? ["http://localhost:3000"];
    options.AddPolicy("ui", policy => policy.WithOrigins(origins).AllowAnyHeader().AllowAnyMethod());
});

var app = builder.Build();

if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}
app.UseCors("ui");
app.MapControllers();

app.Run();

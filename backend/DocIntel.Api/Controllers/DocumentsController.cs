using DocIntel.Api.Services;
using Microsoft.AspNetCore.Mvc;

namespace DocIntel.Api.Controllers;

[ApiController]
[Route("api")]
public sealed class DocumentsController(DocumentService service) : ControllerBase
{
    [HttpGet("health")]
    public IActionResult Health() => Ok(new { status = "ok" });

    [HttpPost("documents")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(50 * 1024 * 1024)]
    public async Task<IActionResult> Upload(IFormFile file, CancellationToken cancellationToken)
    {
        if (file is null)
            return BadRequest(new { error = "No file was uploaded." });
        try
        {
            var id = await service.UploadAsync(file, cancellationToken);
            return Accepted(new { id });
        }
        catch (ArgumentException ex) { return BadRequest(new { error = ex.Message }); }
    }

    [HttpGet("documents")]
    public async Task<IActionResult> List([FromQuery] string? q, CancellationToken cancellationToken)
    {
        if (!string.IsNullOrWhiteSpace(q))
            return Ok(await service.SearchAsync(q, cancellationToken));
        return Ok(await service.ListDocumentsAsync(cancellationToken));
    }

    [HttpGet("documents/{id:long}")]
    public async Task<IActionResult> Get(long id, CancellationToken cancellationToken)
    {
        try { return Ok(await service.GetDocumentAsync(id, cancellationToken)); }
        catch (KeyNotFoundException) { return NotFound(); }
    }

    [HttpGet("documents/{id:long}/result")]
    public async Task<IActionResult> Result(long id, CancellationToken cancellationToken)
    {
        try { return Ok(await service.GetResultAsync(id, cancellationToken)); }
        catch (KeyNotFoundException) { return NotFound(); }
    }

    [HttpPost("documents/{id:long}/retry")]
    public async Task<IActionResult> Retry(long id, CancellationToken cancellationToken)
    {
        var result = await service.RetryAsync(id, cancellationToken);
        return result switch
        {
            RetryResult.Queued => Accepted(new { id, status = "queued" }),
            RetryResult.NotFound => NotFound(),
            RetryResult.NotFailed => Conflict(new { error = "Only failed documents can be retried." }),
            _ => throw new InvalidOperationException("Unknown retry result.")
        };
    }

    [HttpPost("invoices/{id:long}/correction")]
    public async Task<IActionResult> Correct(long id, [FromBody] Dictionary<string, object?> fields, CancellationToken cancellationToken)
    {
        try
        {
            if (!await service.CorrectInvoiceAsync(id, fields, cancellationToken))
                return NotFound();
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { error = ex.Message });
        }
        return Ok(new { id, corrected = true });
    }
}

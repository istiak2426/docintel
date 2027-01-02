using Npgsql;
using System.Security.Cryptography;
using System.Globalization;
using System.Text.Json;

namespace DocIntel.Api.Services;

public sealed class DocumentService(NpgsqlDataSource dataSource, IConfiguration configuration)
{
    private const long MaxUploadBytes = 50 * 1024 * 1024;
    private static readonly HashSet<string> SupportedExtensions = new(StringComparer.OrdinalIgnoreCase)
    {
        ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
        ".txt", ".csv", ".xlsx", ".xlsm", ".xls"
    };

    public async Task<long> UploadAsync(IFormFile file, CancellationToken cancellationToken)
    {
        if (file.Length == 0)
            throw new ArgumentException("The uploaded file is empty.");
        if (file.Length > MaxUploadBytes)
            throw new ArgumentException("Files must be 50 MB or smaller.");
        if (!SupportedExtensions.Contains(Path.GetExtension(file.FileName)))
            throw new ArgumentException("This file type is not supported.");

        var storageRoot = configuration["StorageRoot"] ?? "/app/storage";
        Directory.CreateDirectory(storageRoot);

        string sha256;
        await using (var input = file.OpenReadStream())
            sha256 = Convert.ToHexString(await SHA256.HashDataAsync(input, cancellationToken)).ToLowerInvariant();

        var storagePath = Path.Combine(storageRoot, $"{Guid.NewGuid():N}-{Path.GetFileName(file.FileName)}");
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var transaction = await connection.BeginTransactionAsync(cancellationToken);

        await using var insertDocument = new NpgsqlCommand(
            """
            INSERT INTO documents (file_name, storage_path, mime_type, size_bytes, sha256, status)
            VALUES ($1, $2, $3, $4, $5, 'queued')
            ON CONFLICT (sha256) DO NOTHING
            RETURNING id
            """, connection, transaction);
        insertDocument.Parameters.AddWithValue(file.FileName);
        insertDocument.Parameters.AddWithValue(storagePath);
        insertDocument.Parameters.AddWithValue(file.ContentType);
        insertDocument.Parameters.AddWithValue(file.Length);
        insertDocument.Parameters.AddWithValue(sha256);

        var insertedId = await insertDocument.ExecuteScalarAsync(cancellationToken);
        long id;
        if (insertedId is null)
        {
            await using var findDuplicate = new NpgsqlCommand(
                "SELECT id FROM documents WHERE sha256=$1",
                connection, transaction);
            findDuplicate.Parameters.AddWithValue(sha256);
            id = (long)(await findDuplicate.ExecuteScalarAsync(cancellationToken)
                ?? throw new InvalidOperationException("Conflicting document could not be found."));
        }
        else
        {
            id = (long)insertedId;
            var stored = false;
            try
            {
                await using var input = file.OpenReadStream();
                await using var output = new FileStream(storagePath, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                await input.CopyToAsync(output, cancellationToken);
                stored = true;
            }
            finally
            {
                if (!stored && File.Exists(storagePath))
                    File.Delete(storagePath);
            }

            await using var insertJob = new NpgsqlCommand(
                "INSERT INTO jobs (document_id, job_type, status) VALUES ($1, 'split', 'queued')",
                connection, transaction);
            insertJob.Parameters.AddWithValue(id);
            await insertJob.ExecuteNonQueryAsync(cancellationToken);
        }

        await transaction.CommitAsync(cancellationToken);
        return id;
    }

    public async Task<Dictionary<string, object?>> GetDocumentAsync(long id, CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var command = new NpgsqlCommand(
            "SELECT id, file_name, mime_type, size_bytes, status, error_message, page_count, created_at FROM documents WHERE id=$1",
            connection);
        command.Parameters.AddWithValue(id);
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        if (!await reader.ReadAsync(cancellationToken))
            throw new KeyNotFoundException("Document not found.");

        return new Dictionary<string, object?>
        {
            ["id"] = reader.GetInt64(0),
            ["fileName"] = reader.GetString(1),
            ["mimeType"] = reader.GetString(2),
            ["sizeBytes"] = reader.GetInt64(3),
            ["status"] = reader.GetString(4),
            ["errorMessage"] = reader.IsDBNull(5) ? null : reader.GetString(5),
            ["pageCount"] = reader.IsDBNull(6) ? null : reader.GetInt32(6),
            ["createdAt"] = reader.GetFieldValue<DateTime>(7)
        };
    }

    public async Task<IReadOnlyList<object>> ListDocumentsAsync(CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var command = new NpgsqlCommand(
            "SELECT id, file_name, status, created_at FROM documents ORDER BY created_at DESC, id DESC LIMIT 50",
            connection);
        var documents = new List<object>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            documents.Add(new
            {
                id = reader.GetInt64(0),
                fileName = reader.GetString(1),
                status = reader.GetString(2),
                createdAt = reader.GetFieldValue<DateTime>(3)
            });
        }
        return documents;
    }

    public async Task<object> GetResultAsync(long id, CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        var document = await GetDocumentAsync(id, cancellationToken);
        await using var invoiceCommand = new NpgsqlCommand(
            """
            SELECT i.id, i.page_from, i.page_to, i.invoice_number, i.invoice_date,
                   i.supplier_name, i.customer_name, i.subtotal, i.tax, i.total,
                   i.currency, i.review_status
            FROM invoices i WHERE i.document_id=$1 ORDER BY i.id
            """, connection);
        invoiceCommand.Parameters.AddWithValue(id);
        var invoices = new List<Dictionary<string, object?>>();
        await using (var reader = await invoiceCommand.ExecuteReaderAsync(cancellationToken))
        {
            while (await reader.ReadAsync(cancellationToken))
            {
                invoices.Add(new Dictionary<string, object?>
                {
                    ["id"] = reader.GetInt64(0),
                    ["pageFrom"] = reader.IsDBNull(1) ? null : reader.GetInt32(1),
                    ["pageTo"] = reader.IsDBNull(2) ? null : reader.GetInt32(2),
                    ["invoiceNumber"] = reader.IsDBNull(3) ? null : reader.GetString(3),
                    ["invoiceDate"] = reader.IsDBNull(4) ? null : reader.GetDateTime(4).ToString("yyyy-MM-dd"),
                    ["supplierName"] = reader.IsDBNull(5) ? null : reader.GetString(5),
                    ["customerName"] = reader.IsDBNull(6) ? null : reader.GetString(6),
                    ["subtotal"] = reader.IsDBNull(7) ? null : reader.GetDecimal(7),
                    ["tax"] = reader.IsDBNull(8) ? null : reader.GetDecimal(8),
                    ["total"] = reader.IsDBNull(9) ? null : reader.GetDecimal(9),
                    ["currency"] = reader.IsDBNull(10) ? null : reader.GetString(10),
                    ["reviewStatus"] = reader.GetString(11)
                });
            }
        }

        await using (var lineItemCommand = new NpgsqlCommand(
            """
            SELECT li.invoice_id, li.line_no, li.description, li.quantity, li.unit_price, li.amount
            FROM line_items li JOIN invoices i ON i.id=li.invoice_id
            WHERE i.document_id=$1
            ORDER BY li.invoice_id, li.line_no
            """, connection))
        {
            lineItemCommand.Parameters.AddWithValue(id);
            var lineItems = new Dictionary<long, List<object>>();
            await using var reader = await lineItemCommand.ExecuteReaderAsync(cancellationToken);
            while (await reader.ReadAsync(cancellationToken))
            {
                var invoiceId = reader.GetInt64(0);
                if (!lineItems.TryGetValue(invoiceId, out var items))
                {
                    items = [];
                    lineItems.Add(invoiceId, items);
                }
                items.Add(new
                {
                    lineNo = reader.GetInt32(1),
                    description = reader.IsDBNull(2) ? null : reader.GetString(2),
                    quantity = reader.IsDBNull(3) ? (decimal?)null : reader.GetDecimal(3),
                    unitPrice = reader.IsDBNull(4) ? (decimal?)null : reader.GetDecimal(4),
                    amount = reader.IsDBNull(5) ? (decimal?)null : reader.GetDecimal(5)
                });
            }
            foreach (var invoice in invoices)
            {
                var invoiceId = (long)invoice["id"]!;
                invoice["lineItems"] = lineItems.TryGetValue(invoiceId, out var items) ? items : [];
            }
        }

        await using (var errorCommand = new NpgsqlCommand(
            """
            SELECT ve.invoice_id, ve.rule_code, ve.field_name, ve.severity, ve.message
            FROM validation_errors ve JOIN invoices i ON i.id=ve.invoice_id
            WHERE i.document_id=$1 AND ve.resolved=false
            ORDER BY ve.invoice_id, ve.id
            """, connection))
        {
            errorCommand.Parameters.AddWithValue(id);
            var errorsByInvoice = new Dictionary<long, List<object>>();
            await using var reader = await errorCommand.ExecuteReaderAsync(cancellationToken);
            while (await reader.ReadAsync(cancellationToken))
            {
                var invoiceId = reader.GetInt64(0);
                if (!errorsByInvoice.TryGetValue(invoiceId, out var errors))
                {
                    errors = [];
                    errorsByInvoice.Add(invoiceId, errors);
                }
                errors.Add(new
                {
                    ruleCode = reader.GetString(1),
                    fieldName = reader.IsDBNull(2) ? null : reader.GetString(2),
                    severity = reader.GetString(3),
                    message = reader.GetString(4)
                });
            }
            foreach (var invoice in invoices)
            {
                var invoiceId = (long)invoice["id"]!;
                invoice["validationErrors"] = errorsByInvoice.TryGetValue(invoiceId, out var errors) ? errors : [];
            }
        }

        return new { document, invoices };
    }

    public async Task<IReadOnlyList<object>> SearchAsync(string query, CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var command = new NpgsqlCommand(
            """
            SELECT d.id, d.file_name, d.status, ts_headline('simple', p.content, plainto_tsquery('simple', $1))
            FROM documents d JOIN pages p ON p.document_id=d.id
            WHERE p.search_vector @@ plainto_tsquery('simple', $1)
            LIMIT 50
            """, connection);
        command.Parameters.AddWithValue(query);
        var results = new List<object>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            results.Add(new
            {
                documentId = reader.GetInt64(0),
                fileName = reader.GetString(1),
                status = reader.GetString(2),
                excerpt = reader.IsDBNull(3) ? null : reader.GetString(3)
            });
        }
        return results;
    }

    public async Task<RetryResult> RetryAsync(long id, CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var transaction = await connection.BeginTransactionAsync(cancellationToken);

        await using var readStatus = new NpgsqlCommand(
            "SELECT status FROM documents WHERE id=$1 FOR UPDATE",
            connection, transaction);
        readStatus.Parameters.AddWithValue(id);
        var status = await readStatus.ExecuteScalarAsync(cancellationToken) as string;
        if (status is null)
            return RetryResult.NotFound;
        if (status != "failed")
            return RetryResult.NotFailed;

        await using var command = new NpgsqlCommand(
            "UPDATE documents SET status='queued', error_message=NULL WHERE id=$1",
            connection, transaction);
        command.Parameters.AddWithValue(id);
        await command.ExecuteNonQueryAsync(cancellationToken);

        await using var requeue = new NpgsqlCommand(
            "UPDATE jobs SET status='queued', attempts=0, run_after=now(), locked_at=NULL, last_error=NULL WHERE document_id=$1 AND status='failed'",
            connection, transaction);
        requeue.Parameters.AddWithValue(id);
        var requeuedJobs = await requeue.ExecuteNonQueryAsync(cancellationToken);
        if (requeuedJobs == 0)
        {
            await using var insertJob = new NpgsqlCommand(
                "INSERT INTO jobs(document_id, job_type, status) VALUES($1, 'split', 'queued')",
                connection, transaction);
            insertJob.Parameters.AddWithValue(id);
            await insertJob.ExecuteNonQueryAsync(cancellationToken);
        }

        await transaction.CommitAsync(cancellationToken);
        return RetryResult.Queued;
    }

    public async Task<bool> CorrectInvoiceAsync(long invoiceId, Dictionary<string, object?> fields, CancellationToken cancellationToken)
    {
        await using var connection = await dataSource.OpenConnectionAsync(cancellationToken);
        await using var transaction = await connection.BeginTransactionAsync(cancellationToken);
        foreach (var (fieldName, value) in fields)
        {
            if (!CorrectionFields.TryGetValue(fieldName, out var postgresType))
                throw new ArgumentException($"Field '{fieldName}' cannot be corrected.");
            var stringValue = FormatCorrectionValue(value);
            if (stringValue is not null && postgresType == "numeric" &&
                !decimal.TryParse(stringValue, NumberStyles.Number, CultureInfo.InvariantCulture, out _))
                throw new ArgumentException($"Field '{fieldName}' must be a valid number.");
            if (stringValue is not null && postgresType == "date" &&
                !DateOnly.TryParseExact(stringValue, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out _))
                throw new ArgumentException($"Field '{fieldName}' must use YYYY-MM-DD format.");

            await using var readOldValue = new NpgsqlCommand(
                $"SELECT {fieldName}::text FROM invoices WHERE id=$1 FOR UPDATE",
                connection, transaction);
            readOldValue.Parameters.AddWithValue(invoiceId);
            var oldValue = await readOldValue.ExecuteScalarAsync(cancellationToken);
            if (oldValue is null)
                return false;

            await using var command = new NpgsqlCommand(
                $"""
                UPDATE invoices SET {fieldName} = $1::{postgresType}, review_status='corrected'
                WHERE id=$2
                """, connection, transaction);
            command.Parameters.AddWithValue(stringValue is null ? DBNull.Value : stringValue);
            command.Parameters.AddWithValue(invoiceId);
            await command.ExecuteNonQueryAsync(cancellationToken);

            await using var history = new NpgsqlCommand(
                "INSERT INTO corrections(invoice_id, field_name, old_value, new_value) VALUES($1,$2,$3,$4)",
                connection, transaction);
            history.Parameters.AddWithValue(invoiceId);
            history.Parameters.AddWithValue(fieldName);
            history.Parameters.AddWithValue(oldValue is null or DBNull ? DBNull.Value : oldValue);
            history.Parameters.AddWithValue(stringValue is null ? DBNull.Value : stringValue);
            await history.ExecuteNonQueryAsync(cancellationToken);
        }
        await transaction.CommitAsync(cancellationToken);
        return true;
    }

    private static string? FormatCorrectionValue(object? value) =>
        value is JsonElement { ValueKind: JsonValueKind.Null } ? null : value?.ToString();

    private static readonly IReadOnlyDictionary<string, string> CorrectionFields =
        new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["invoice_number"] = "text",
            ["invoice_date"] = "date",
            ["supplier_name"] = "text",
            ["customer_name"] = "text",
            ["subtotal"] = "numeric",
            ["tax"] = "numeric",
            ["total"] = "numeric",
            ["currency"] = "text"
        };
}

public enum RetryResult
{
    Queued,
    NotFound,
    NotFailed
}

using ARQ.Gateway.RefData.Repositories;
using ARQ.RD;
using System.Diagnostics;

namespace ARQ.Gateway.RefData.Endpoints;

public static class RefDataEndpoints
{
    public static IEndpointRouteBuilder MapRefDataEndpoints(this IEndpointRouteBuilder builder)
    {
        var grp = builder.MapGroup("/api/refdata/");

        grp.MapGet(
            "records/{entityType}",
            GetRecords);

        grp.MapGet(
            "records/{entityType}/{id}",
            GetRecord);

        grp.MapGet(
            "entities",
            GetEntities);

        grp.MapGet(
            "metadata/{entityType}",
            GetMetadata);

        return builder;
    }

    internal static IResult GetRecords(string entityType, IRefDataLiveRepository repo)
    {
        ICache? cache = repo.getCache(entityType);
        if (cache == null)
            return Results.NotFound();
    
        try
        {
            var records = cache.getList();
            return new CacheResult(cache, Results.Ok(records));
        }
        catch
        {
            cache.Dispose();
            throw;
        }
    }

    internal static IResult GetRecord(string entityType, string id, IRefDataLiveRepository repo)
    {
        ICache? cache = repo.getCache(entityType);
        if (cache == null)
            return Results.NotFound(new { Error = $"Reference data entity '{entityType}' is not supported." });

        try
        {
            var guid = Guid.TryParse(id, out var parsedGuid) ? parsedGuid : Guid.Empty;
            var record = cache.getRecord(guid);
            IResult result = record == null
                ? Results.NotFound(new { Error = $"Record with ID '{id}' not found." })
                : Results.Ok(record);

            return new CacheResult(cache, result);
        }
        catch
        {
            cache.Dispose();
            throw;
        }
    }

    internal static IResult GetMetadata(string entityType, IRefDataMetaRepository repo)
    {
        try
        {
            var memberInfos = repo.GetRecordMemberInfosForEntity(entityType);
            return Results.Ok(memberInfos);
        }
        catch (ArgumentException ex)
        {
            return Results.NotFound(new { Error = ex.Message });
        }
    }

    internal static IResult GetEntities(IRefDataMetaRepository repo)
    {
        var entityTypes = repo.GetEntityTypes();
        return Results.Ok(entityTypes);
    }
}

using ARQ.RD;

namespace ARQ.Gateway.RefData.Endpoints;

// Class that keeps cache alive until the result is executed, then disposes of it
// Used when result holds an object that reads data owned by the cache (e.g. Results.Ok(cache.getList()))
internal sealed class CacheResult(ICache cache, IResult result)
    : IResult, IStatusCodeHttpResult, IValueHttpResult
{
    public int? StatusCode => (result as IStatusCodeHttpResult)?.StatusCode;
    public object? Value => (result as IValueHttpResult)?.Value;

    public async Task ExecuteAsync(HttpContext httpContext)
    {
        using (cache)
        {
            await result.ExecuteAsync(httpContext);
        }
    }
}

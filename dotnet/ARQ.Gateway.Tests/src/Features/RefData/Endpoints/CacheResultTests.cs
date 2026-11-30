using ARQ.Gateway.RefData.Endpoints;
using ARQ.RD;
using Microsoft.AspNetCore.Http;

namespace ARQ.Gateway.Tests.Features.RefData.Endpoints;

public class CacheResultTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task RetainsCacheThroughExecutionAndDisposesOnCompletion(bool failResponse)
    {
        var cache = new FakeCache();
        var proceed = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var response = new CallbackResult(async _ =>
        {
            Assert.False(cache.IsDisposed);
            await proceed.Task;
            Assert.False(cache.IsDisposed);
            if (failResponse)
                throw new InvalidOperationException("Deliberate response failure");
        });
        var result = new CacheResult(cache, response);

        var execution = result.ExecuteAsync(new DefaultHttpContext());
        Assert.False(cache.IsDisposed);
        Assert.False(execution.IsCompleted);
        proceed.SetResult();

        if (failResponse)
            await Assert.ThrowsAsync<InvalidOperationException>(() => execution);
        else
            await execution;

        Assert.True(cache.IsDisposed);
    }

    private sealed class CallbackResult(Func<HttpContext, Task> execute) : IResult
    {
        public Task ExecuteAsync(HttpContext httpContext) => execute(httpContext);
    }

    private sealed class FakeCache : ICache
    {
        public bool IsDisposed { get; private set; }

        public IRecord getRecord(ARQ.ID.UUID id) => throw new NotSupportedException();
        public IEnumerable<IRecord> getList() => throw new NotSupportedException();
        public void Dispose() => IsDisposed = true;
    }
}

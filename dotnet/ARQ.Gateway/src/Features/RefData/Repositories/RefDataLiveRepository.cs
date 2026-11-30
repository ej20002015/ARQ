using ARQ.RD;

namespace ARQ.Gateway.RefData.Repositories;

public sealed class RefDataLiveRepository : IRefDataLiveRepository, IDisposable
{
    private readonly ARQ.RD.LiveRepository _repo;

    public RefDataLiveRepository(string sourceDsh, string messagingDsh)
    {
        using var builder = new ARQ.RD.LiveRepositoryBuilder();
        builder.fromSource(sourceDsh)
               .withMessagingFeed(messagingDsh);

        _repo = builder.build();
    }

    public ICache? getCache(string entityName) => _repo.getByName(entityName);

    public Task StartAsync(CancellationToken cancellationToken)
    {
        _repo.start();
        return Task.CompletedTask;
    }

    public Task StopAsync(CancellationToken cancellationToken)
    {
        _repo.stop();
        return Task.CompletedTask;
    }

    public void Dispose() => _repo.Dispose();
}

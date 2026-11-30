using ARQ.Gateway.RefData.Repositories;

namespace ARQ.Gateway.RefData;

public static class ServiceCollectionExtensions
{
    public static IServiceCollection AddRefData(this IServiceCollection services)
    {
        services.AddSingleton<IRefDataLiveRepository>(_ => new RefDataLiveRepository("ClickHouseDB", "NATS"));
        services.AddSingleton<IHostedService>(sp => sp.GetRequiredService<IRefDataLiveRepository>());
        services.AddSingleton<IRefDataMetaRepository, RefDataMetaRepository>();

        return services;
    }
}

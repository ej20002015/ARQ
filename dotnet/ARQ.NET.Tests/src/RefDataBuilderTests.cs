namespace ARQ.NET.Tests;

public class RefDataBuilderTests
{
    [Fact]
    public void RepositoryBuilderReturnsItselfAndPropagatesValidationErrors()
    {
        using var builder = new RD.RepositoryBuilder();

        Assert.Same(builder, builder.fromSource("example-source"));
        Assert.Same(builder, builder.fromSource(""));
        var exception = Assert.Throws<ApplicationException>(() => builder.build());
        Assert.Contains("reference-data source", exception.Message);
    }

    [Fact]
    public void LiveRepositoryBuilderReturnsItselfAndPropagatesValidationErrors()
    {
        using var builder = new RD.LiveRepositoryBuilder();

        Assert.Same(builder, builder.fromSource("example-source"));
        var exception = Assert.Throws<ApplicationException>(() => builder.build());
        Assert.Contains("messaging feed", exception.Message);
        Assert.Same(builder, builder.withMessagingFeed("example-messaging"));
        Assert.Same(builder, builder.fromSource(""));
        exception = Assert.Throws<ApplicationException>(() => builder.build());
        Assert.Contains("reference-data source", exception.Message);
        Assert.True(typeof(RD.Repository).IsAssignableFrom(typeof(RD.LiveRepository)));
    }
}

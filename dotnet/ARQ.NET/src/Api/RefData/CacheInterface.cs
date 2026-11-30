namespace ARQ.RD;

public interface ICache : IDisposable
{
    IRecord getRecord(ARQ.ID.UUID id);
    IEnumerable<IRecord> getList();
}

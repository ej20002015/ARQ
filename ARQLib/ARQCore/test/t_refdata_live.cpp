#include <ARQCore/refdata_live.h>

#include <gtest/gtest.h>

#include <chrono>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

using namespace ARQ;
using namespace ARQ::RD;

namespace
{

Record<Currency> makeCurrencyRecord( const uint8_t marker, std::string ccyID, std::string name )
{
	Record<Currency> record;
	record.header.uuid.bytes.back() = marker;
	record.header.version           = 1;
	record.data.uuid                = record.header.uuid;
	record.data.ccyID               = std::move( ccyID );
	record.data.name                = std::move( name );
	return record;
}

template<c_RefData T>
class TestEntitySource final : public IEntitySource<T>
{
public:
	void setRecords( std::vector<Record<T>> records )
	{
		std::lock_guard lock( m_mutex );
		m_records = std::move( records );
	}

	void pauseFetches()
	{
		std::lock_guard lock( m_mutex );
		m_paused = true;
	}

	void releaseFetches()
	{
		{
			std::lock_guard lock( m_mutex );
			m_paused = false;
		}
		m_cv.notify_all();
	}

	void failNextFetch()
	{
		std::lock_guard lock( m_mutex );
		m_failNextFetch = true;
	}

	bool waitForFetchCount( const size_t count ) const
	{
		std::unique_lock lock( m_mutex );
		return m_cv.wait_for( lock, std::chrono::seconds( 5 ), [this, count] { return m_fetchCount >= count; } );
	}

	size_t fetchCount() const
	{
		std::lock_guard lock( m_mutex );
		return m_fetchCount;
	}

	std::vector<Record<T>> fetch() const override
	{
		std::unique_lock lock( m_mutex );
		auto records = m_records;
		const bool fail = std::exchange( m_failNextFetch, false );
		++m_fetchCount;
		m_cv.notify_all();
		m_cv.wait( lock, [this] { return !m_paused; } );
		if( fail )
			throw ARQException( "Deliberate reference-data fetch failure" );
		return records;
	}

	void insert( const std::vector<Record<T>>& ) override {}

private:
	std::vector<Record<T>>           m_records;
	mutable std::mutex               m_mutex;
	mutable std::condition_variable  m_cv;
	mutable size_t                   m_fetchCount    = 0;
	mutable bool                     m_failNextFetch = false;
	bool                             m_paused        = false;
};

class TestSubscription final : public ISubscription
{
public:
	int64_t          getID()                            override { return 0; }
	std::string_view getTopic()                         override { return LiveRefDataUpdater::UPDATE_TOPIC; }
	bool             isValid()                          override { return true; }
	SubStats         getStats()                         override { return {}; }
	void             unsubscribe()                      override {}
	void             drain( std::chrono::milliseconds ) override {}
};

class TestMessagingService final : public IMessagingService
{
public:
	std::unique_ptr<ISubscription> subscribe( const std::string_view topic, std::shared_ptr<ISubscriptionHandler> handler ) override
	{
		EXPECT_EQ( topic, LiveRefDataUpdater::UPDATE_TOPIC );
		m_handler = std::move( handler );
		return std::make_unique<TestSubscription>();
	}

	void notify( const std::string_view entityName )
	{
		Message msg{
			.data  = Buffer( entityName.data(), entityName.size() ),
			.topic = std::string( LiveRefDataUpdater::UPDATE_TOPIC )
		};
		m_handler->onMsg( std::move( msg ) );
	}

	void        publish( std::string_view, const Message& ) override {}
	void        registerEventCallback( const MessagingEventCallbackFunc& ) override {}
	GlobalStats getStats() const override { return {}; }

private:
	std::shared_ptr<ISubscriptionHandler> m_handler;
};

}

class LiveRefDataUpdaterTest : public ::testing::Test
{
protected:
	static constexpr std::string_view SOURCE_DSH    = "TEST_LIVE_REFDATA_SOURCE";
	static constexpr std::string_view MESSAGING_DSH = "TEST_LIVE_REFDATA_MESSAGING";

	void SetUp() override
	{
		auto source = std::make_shared<Source>();
		auto currencySource = std::make_unique<TestEntitySource<Currency>>();
		auto userSource = std::make_unique<TestEntitySource<User>>();
		m_currencySource = currencySource.get();
		m_userSource     = userSource.get();
		source->registerEntitySource<Currency>( std::move( currencySource ) );
		source->registerEntitySource<User>( std::move( userSource ) );
		SourceFactory::inst().addCustomSource( SOURCE_DSH, source );

		m_messaging = std::make_shared<TestMessagingService>();
		MessagingServiceFactory::inst().addCustomService( MESSAGING_DSH, m_messaging );
		m_repository = std::make_shared<Repository>( SOURCE_DSH );
		m_updater = LiveRefDataUpdater::create( m_repository, MESSAGING_DSH );
	}

	void TearDown() override
	{
		m_currencySource->releaseFetches();
		m_userSource->releaseFetches();
		m_updater->stop();
		MessagingServiceFactory::inst().delCustomService( MESSAGING_DSH );
		SourceFactory::inst().delCustomSource( SOURCE_DSH );
	}

	TestEntitySource<Currency>*           m_currencySource = nullptr;
	TestEntitySource<User>*               m_userSource     = nullptr;
	std::shared_ptr<TestMessagingService> m_messaging;
	std::shared_ptr<Repository>           m_repository;
	std::shared_ptr<LiveRefDataUpdater>   m_updater;
};

TEST_F( LiveRefDataUpdaterTest, RefreshesOnlyTheNotifiedType )
{
	const auto original = makeCurrencyRecord( 1, "GBP", "Original" );
	const auto removed  = makeCurrencyRecord( 2, "EUR", "Euro" );
	m_currencySource->setRecords( { original, removed } );
	const auto oldCurrencies = m_repository->get<Currency>();
	const auto oldUsers      = m_repository->get<User>();

	auto updated = makeCurrencyRecord( 1, "USD", "Updated" );
	updated.header.version = 2;
	const auto added = makeCurrencyRecord( 3, "JPY", "Yen" );
	m_currencySource->setRecords( { updated, added } );
	m_currencySource->pauseFetches();
	m_updater->start();
	m_messaging->notify( "UnknownEntity" );
	m_messaging->notify( "Currency" );
	ASSERT_TRUE( m_currencySource->waitForFetchCount( 2 ) );
	EXPECT_EQ( m_repository->get<Currency>(), oldCurrencies );

	m_currencySource->releaseFetches();
	m_updater->stop();
	const auto currencies = m_repository->get<Currency>();
	EXPECT_NE( currencies, oldCurrencies );
	EXPECT_EQ( currencies->size(), 2 );
	const auto updatedRecord = currencies->getRecordByIndex( "ccyID", "USD" );
	ASSERT_TRUE( updatedRecord );
	EXPECT_EQ( updatedRecord->header.uuid, original.header.uuid );
	EXPECT_EQ( updatedRecord->header.version, 2 );
	EXPECT_EQ( updatedRecord->data.name, "Updated" );
	EXPECT_TRUE( currencies->getByIndex( "ccyID", "JPY" ) );
	EXPECT_FALSE( currencies->getByIndex( "ccyID", "GBP" ) );
	EXPECT_FALSE( currencies->getRecord( removed.header.uuid ) );
	EXPECT_EQ( oldCurrencies->size(), 2 );
	const auto originalCurrency = oldCurrencies->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( originalCurrency );
	EXPECT_EQ( originalCurrency->name, "Original" );
	EXPECT_TRUE( oldCurrencies->getRecord( removed.header.uuid ) );
	EXPECT_EQ( m_repository->get<User>(), oldUsers );
	EXPECT_EQ( m_userSource->fetchCount(), 1 );
	EXPECT_EQ( m_currencySource->fetchCount(), 2 );
}

TEST_F( LiveRefDataUpdaterTest, CoalescesNotificationsDuringReload )
{
	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Original" ) } );
	const auto originalCache = m_repository->get<Currency>();
	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "First update" ) } );
	m_currencySource->pauseFetches();
	m_updater->start();
	m_messaging->notify( "Currency" );
	ASSERT_TRUE( m_currencySource->waitForFetchCount( 2 ) );

	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Latest update" ) } );
	m_messaging->notify( "Currency" );
	m_messaging->notify( "Currency" );
	m_messaging->notify( "Currency" );
	// The worker reaches User after the queued Currency refresh, completing the batch.
	m_messaging->notify( "User" );
	m_currencySource->releaseFetches();
	ASSERT_TRUE( m_userSource->waitForFetchCount( 1 ) );
	m_updater->stop();

	EXPECT_EQ( m_currencySource->fetchCount(), 3 ); // Initial load and two refreshes.
	const auto currencies = m_repository->get<Currency>();
	const auto latestCurrency = currencies->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( latestCurrency );
	EXPECT_EQ( latestCurrency->name, "Latest update" );
	const auto originalCurrency = originalCache->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( originalCurrency );
	EXPECT_EQ( originalCurrency->name, "Original" );
}

TEST_F( LiveRefDataUpdaterTest, KeepsPreviousCacheWhenReloadFails )
{
	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Original" ) } );
	const auto originalCache = m_repository->get<Currency>();
	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Updated" ) } );
	m_currencySource->failNextFetch();
	m_currencySource->pauseFetches();
	m_updater->start();
	m_messaging->notify( "Currency" );
	ASSERT_TRUE( m_currencySource->waitForFetchCount( 2 ) );
	// Reaching the next entity proves the worker has handled the failed fetch.
	m_messaging->notify( "User" );
	m_currencySource->releaseFetches();
	ASSERT_TRUE( m_userSource->waitForFetchCount( 1 ) );
	EXPECT_EQ( m_repository->get<Currency>(), originalCache );

	m_currencySource->pauseFetches();
	m_messaging->notify( "Currency" );
	ASSERT_TRUE( m_currencySource->waitForFetchCount( 3 ) );
	m_currencySource->releaseFetches();
	m_updater->stop();

	const auto currencies = m_repository->get<Currency>();
	EXPECT_NE( currencies, originalCache );
	const auto updatedCurrency = currencies->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( updatedCurrency );
	EXPECT_EQ( updatedCurrency->name, "Updated" );
	const auto originalCurrency = originalCache->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( originalCurrency );
	EXPECT_EQ( originalCurrency->name, "Original" );
	EXPECT_EQ( m_currencySource->fetchCount(), 3 );
}

class LiveRepositoryTest : public LiveRefDataUpdaterTest
{
};

TEST_F( LiveRepositoryTest, ForwardsReadsReloadsAndLiveUpdatesToExistingRepository )
{
	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Original" ) } );
	LiveRepository liveRepository( m_updater );
	EXPECT_EQ( liveRepository.repository(), m_repository );
	const auto originalCache = liveRepository.get<Currency>();
	EXPECT_EQ( originalCache, m_repository->get<Currency>() );

	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Manual reload" ) } );
	liveRepository.reload<Currency>();
	const auto reloadedCache = liveRepository.get<Currency>();
	EXPECT_NE( reloadedCache, originalCache );
	EXPECT_EQ( reloadedCache, m_repository->get<Currency>() );
	const auto reloadedCurrency = reloadedCache->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( reloadedCurrency );
	EXPECT_EQ( reloadedCurrency->name, "Manual reload" );

	m_currencySource->setRecords( { makeCurrencyRecord( 1, "GBP", "Live update" ) } );
	m_currencySource->pauseFetches();
	liveRepository.start();
	m_messaging->notify( "Currency" );
	ASSERT_TRUE( m_currencySource->waitForFetchCount( 3 ) );
	m_currencySource->releaseFetches();
	liveRepository.stop();

	const auto liveCache = liveRepository.get<Currency>();
	EXPECT_EQ( liveCache, m_repository->get<Currency>() );
	const auto liveCurrency = liveCache->getByIndex( "ccyID", "GBP" );
	ASSERT_TRUE( liveCurrency );
	EXPECT_EQ( liveCurrency->name, "Live update" );
}

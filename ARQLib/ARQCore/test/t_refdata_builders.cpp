#include <ARQCore/refdata_builders.h>

#include <gtest/gtest.h>

using namespace ARQ;
using namespace ARQ::RD;

namespace
{

class TestCurrencySource final : public IEntitySource<Currency>
{
public:
	std::vector<Record<Currency>> fetch() const override
	{
		Record<Currency> record;
		record.header.uuid.bytes.back() = 1;
		record.data.uuid                = record.header.uuid;
		record.data.ccyID               = "GBP";
		return { record };
	}

	void insert( const std::vector<Record<Currency>>& ) override {}
};

class TestMessagingService final : public IMessagingService
{
public:
	std::unique_ptr<ISubscription> subscribe( std::string_view, std::shared_ptr<ISubscriptionHandler> ) override
	{
		ADD_FAILURE() << "Building a live repository should leave subscription startup to the caller";
		return nullptr;
	}

	void        publish( std::string_view, const Message& ) override {}
	void        registerEventCallback( const MessagingEventCallbackFunc& ) override {}
	GlobalStats getStats() const override { return {}; }
};

}

class RefDataBuildersTest : public ::testing::Test
{
protected:
	static constexpr std::string_view SOURCE_DSH    = "TEST_REFDATA_BUILDERS_SOURCE";
	static constexpr std::string_view MESSAGING_DSH = "TEST_REFDATA_BUILDERS_MESSAGING";

	void SetUp() override
	{
		auto source = std::make_shared<Source>();
		source->registerEntitySource<Currency>( std::make_unique<TestCurrencySource>() );
		SourceFactory::inst().addCustomSource( SOURCE_DSH, source );
		MessagingServiceFactory::inst().addCustomService( MESSAGING_DSH, std::make_shared<TestMessagingService>() );
	}

	void TearDown() override
	{
		MessagingServiceFactory::inst().delCustomService( MESSAGING_DSH );
		SourceFactory::inst().delCustomSource( SOURCE_DSH );
	}
};

TEST_F( RefDataBuildersTest, BuildsRepositoryFromConfiguredSource )
{
	const auto repository = RepositoryBuilder().fromSource( SOURCE_DSH ).build();
	ASSERT_NE( repository, nullptr );
	EXPECT_TRUE( repository->get<Currency>()->getByIndex( "ccyID", "GBP" ) );
}

TEST_F( RefDataBuildersTest, BuildsLiveRepositoryWithExplicitStartup )
{
	const auto liveRepository = LiveRepositoryBuilder()
		.fromSource( SOURCE_DSH )
		.withMessagingFeed( MESSAGING_DSH )
		.build();
	ASSERT_NE( liveRepository, nullptr );
	const auto currencies = liveRepository->get<Currency>();
	EXPECT_TRUE( currencies->getByIndex( "ccyID", "GBP" ) );
	EXPECT_EQ( currencies, liveRepository->repository()->get<Currency>() );
}

TEST_F( RefDataBuildersTest, RejectsMissingConfiguration )
{
	EXPECT_THROW( static_cast<void>( RepositoryBuilder().build() ), ARQException );
	EXPECT_THROW( static_cast<void>( LiveRepositoryBuilder().withMessagingFeed( MESSAGING_DSH ).build() ), ARQException );
	EXPECT_THROW( static_cast<void>( LiveRepositoryBuilder().fromSource( SOURCE_DSH ).build() ), ARQException );
}

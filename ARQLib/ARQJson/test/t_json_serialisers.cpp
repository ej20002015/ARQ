#include <ARQCore/serialiser.h>
#include <ARQCore/refdata_commands.h>
#include <ARQCore/refdata_command_manager.h>
#include <ARQMarket/mktdata_entities.h>
#include <ARQMarket/mktdata_live_store.h>
#include <ARQUtils/error.h>

#include <gtest/gtest.h>

#include <cstring>
#include <string>
#include <string_view>

using namespace ARQ;

namespace
{

const ID::UUID       UUID_1 = ID::UUID::fromString( "0192f0a0-1234-7abc-8def-0123456789ab" );
const Time::DateTime TS_1( Time::Microseconds( 1'700'000'000'123'456 ) );

std::shared_ptr<Serialiser> jsonSerialiser()
{
	return SerialiserFactory::inst().create( SerialiserFactory::SerialiserImpl::JSON );
}

std::string text( const Buffer& buf )
{
	return std::string( reinterpret_cast<const char*>( buf.data.get() ), buf.size );
}

Buffer buffer( const std::string_view text )
{
	Buffer buf( text.size() );
	std::memcpy( buf.data.get(), text.data(), text.size() );
	return buf;
}

template<typename T>
T deserialise( const std::string_view json )
{
	const Buffer buf = buffer( json );
	return jsonSerialiser()->deserialise<T>( BufferView( buf.data.get(), buf.size ) );
}

RD::Record<RD::User> makeUserRecord()
{
	return { .header = { .uuid = UUID_1, .isActive = false, .lastUpdatedTs = TS_1, .lastUpdatedBy = "ops", .version = 7 },
	         .data   = { .userID = "u1", .fullName = "Jane Doe", .email = "jane@example.com", .tradingDesk = "FX" } };
}

}

TEST( JSONSerialisers, RecordIsWrittenInMemberOrder )
{
	const Buffer buf = jsonSerialiser()->serialise( makeUserRecord() );

	EXPECT_EQ( text( buf ),
	           R"({"header":{"uuid":"0192f0a0-1234-7abc-8def-0123456789ab","isActive":false,"lastUpdatedTs":"2023-11-14T22:13:20.123456Z","lastUpdatedBy":"ops","version":7},)"
	           R"("data":{"userID":"u1","fullName":"Jane Doe","email":"jane@example.com","tradingDesk":"FX"}})" );
}

TEST( JSONSerialisers, RecordRoundTrips )
{
	const RD::Record<RD::User> input = makeUserRecord();
	const Buffer buf = jsonSerialiser()->serialise( input );
	const auto output = jsonSerialiser()->deserialise<RD::Record<RD::User>>( BufferView( buf.data.get(), buf.size ) );

	EXPECT_EQ( output.header.uuid, input.header.uuid );
	EXPECT_EQ( output.header.isActive, input.header.isActive );
	EXPECT_EQ( output.header.lastUpdatedTs, input.header.lastUpdatedTs );
	EXPECT_EQ( output.header.lastUpdatedBy, input.header.lastUpdatedBy );
	EXPECT_EQ( output.header.version, input.header.version );
	EXPECT_EQ( output.data.userID, input.data.userID );
	EXPECT_EQ( output.data.tradingDesk, input.data.tradingDesk );
}

TEST( JSONSerialisers, AbsentOptionalIsNullAndReadsBackEmpty )
{
	RD::Record<RD::User> input = makeUserRecord();
	input.data.tradingDesk.reset();

	const Buffer buf = jsonSerialiser()->serialise( input );
	EXPECT_NE( text( buf ).find( R"("tradingDesk":null)" ), std::string::npos );

	const auto output = jsonSerialiser()->deserialise<RD::Record<RD::User>>( BufferView( buf.data.get(), buf.size ) );
	EXPECT_FALSE( output.data.tradingDesk.has_value() );
}

TEST( JSONSerialisers, MissingOptionalKeyReadsEmpty )
{
	const auto user = deserialise<RD::Cmd::Upsert<RD::User>>(
		R"({"targetUUID":"0192f0a0-1234-7abc-8def-0123456789ab","data":{"userID":"u1","fullName":"A","email":"a@x"},"updatedBy":"ops","expectedVersion":0})" );

	EXPECT_FALSE( user.data.tradingDesk.has_value() );
}

TEST( JSONSerialisers, MissingRequiredFieldIsRejected )
{
	EXPECT_THROW( deserialise<RD::Cmd::Deactivate<RD::User>>( R"({"targetUUID":"0192f0a0-1234-7abc-8def-0123456789ab","updatedBy":"ops"})" ), ARQException );
}

TEST( JSONSerialisers, MalformedJSONIsRejected )
{
	EXPECT_THROW( deserialise<RD::Cmd::Deactivate<RD::User>>( R"({"targetUUID":)" ), ARQException );
}

TEST( JSONSerialisers, MktDataRecordMessageRoundTrips )
{
	const MD::RecordMessage<MD::EQPrice> input{
		.record  = { .header = { .id = "VOD.L", .asofTs = TS_1, .isActive = true, .lastUpdatedTs = TS_1, .lastUpdatedBy = "feed" },
		             .data   = { .last = 72.5, .bid = 72.4, .ask = 72.6, .open = 71.0, .close = 72.1, .volume = 1000, .vwap = 72.45 } },
		.mktName = "LIVE" };

	const Buffer buf = jsonSerialiser()->serialise( input );
	const auto output = jsonSerialiser()->deserialise<MD::RecordMessage<MD::EQPrice>>( BufferView( buf.data.get(), buf.size ) );

	EXPECT_EQ( output.mktName, "LIVE" );
	EXPECT_EQ( output.record.header.asofTs, TS_1 );
	EXPECT_EQ( output.record.data.bid, 72.4 );
	EXPECT_EQ( output.record.data.volume, 1000 );
	EXPECT_EQ( output.record.data.vwap, 72.45 );
}

TEST( JSONSerialisers, CommandResponseWritesStatusByName )
{
	const RD::CommandResponse input{ .corrID = UUID_1, .status = RD::CommandResponse::REJECTED, .message = std::nullopt };

	const Buffer buf = jsonSerialiser()->serialise( input );
	EXPECT_EQ( text( buf ), R"({"corrID":"0192f0a0-1234-7abc-8def-0123456789ab","status":"REJECTED","message":null})" );

	const auto output = jsonSerialiser()->deserialise<RD::CommandResponse>( BufferView( buf.data.get(), buf.size ) );
	EXPECT_EQ( output.corrID, input.corrID );
	EXPECT_EQ( output.status, RD::CommandResponse::REJECTED );
	EXPECT_FALSE( output.message.has_value() );
}

TEST( JSONSerialisers, UnknownCommandResponseStatusIsRejected )
{
	EXPECT_THROW( deserialise<RD::CommandResponse>( R"({"corrID":"0192f0a0-1234-7abc-8def-0123456789ab","status":"MAYBE"})" ), ARQException );
}

TEST( JSONSerialisers, MarketUpdateBatchRoundTrips )
{
	MD::MarketUpdateBatch input;
	input.marketName     = MD::MarketName::LIVE;
	input.sourcePosition = { .tp = { "mktdata.fxr", 3 }, .offset = 42 };
	input.records.get<MD::Record<MD::FXRate>>().push_back(
		{ .header = { .id = "GBPUSD", .asofTs = TS_1, .lastUpdatedTs = TS_1, .lastUpdatedBy = "feed" }, .data = { .mid = 1.25, .bid = 1.2499, .ask = 1.2501 } } );

	const Buffer buf = jsonSerialiser()->serialise( input );
	EXPECT_NE( text( buf ).find( R"("EQPrice":[])" ), std::string::npos );
	EXPECT_NE( text( buf ).find( R"("sourcePosition":{"tp":{"topic":"mktdata.fxr","partition":3},"offset":42})" ), std::string::npos );

	const auto output = jsonSerialiser()->deserialise<MD::MarketUpdateBatch>( BufferView( buf.data.get(), buf.size ) );
	EXPECT_EQ( output.marketName, input.marketName );
	EXPECT_EQ( output.sourcePosition, input.sourcePosition );
	ASSERT_EQ( output.records.get<MD::Record<MD::FXRate>>().size(), 1 );
	EXPECT_EQ( output.records.get<MD::Record<MD::FXRate>>()[0].header.id, "GBPUSD" );
	EXPECT_EQ( output.records.get<MD::Record<MD::FXRate>>()[0].data.bid, 1.2499 );
	EXPECT_TRUE( output.records.get<MD::Record<MD::EQPrice>>().empty() );
}

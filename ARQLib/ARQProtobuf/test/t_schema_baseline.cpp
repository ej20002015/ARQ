// Tests for the Phase 1 schema-evolution baseline (see docs/design/schema-evolution.md).
//
// The wire layout checked here is permanent: field numbers come from the explicit ids in
// codegen/definitions and must never change. If one of the layout tests fails, the change
// is almost certainly a breaking wire change rather than a test that needs updating.

#include "../src/proto_refdata_entity_serialisers.h"
#include "../src/proto_refdata_command_serialisers.h"

#include <ARQProtobuf/rd_entity_proto_converters.h>
#include <ARQProtobuf/md_entity_proto_converters.h>
#include <ARQCore/refdata_commands.h>
#include <ARQUtils/error.h>

#include <proto_gen/refdata_entities.pb.h>
#include <proto_gen/refdata_commands.pb.h>
#include <proto_gen/mktdata_entities.pb.h>

#include <gtest/gtest.h>

#include <string>
#include <utility>
#include <vector>

using namespace ARQ;

namespace
{

using FieldLayout = std::vector<std::pair<std::string, int>>;

void expectLayout( const google::protobuf::Descriptor* const descriptor, const FieldLayout& expected )
{
	ASSERT_NE( descriptor, nullptr );
	EXPECT_EQ( descriptor->field_count(), static_cast<int>( expected.size() ) ) << descriptor->full_name();

	for( const auto& [name, number] : expected )
	{
		const google::protobuf::FieldDescriptor* const field = descriptor->FindFieldByName( name );
		ASSERT_NE( field, nullptr ) << descriptor->full_name() << " is missing field " << name;
		EXPECT_EQ( field->number(), number ) << descriptor->full_name() << "." << name;
		// Every singular field must track presence so readers can tell absent from zero
		if( !field->is_repeated() )
			EXPECT_TRUE( field->has_presence() ) << descriptor->full_name() << "." << name << " has no explicit presence";
	}
}

ID::UUID makeUUID( const uint8_t marker )
{
	ID::UUID id;
	id.bytes.back() = marker;
	return id;
}

}

// ---------------------------------------------------------------------------
// Wire layout of the baseline (r1) schemas
// ---------------------------------------------------------------------------

TEST( SchemaBaselineTest, RefDataEntityLayoutsUseExplicitIdsAndNoInlineUUID )
{
	expectLayout( Proto::RD::Currency::descriptor(), {
		{ "ccy_id", 1 }, { "name", 2 }, { "decimal_places", 3 }, { "settlement_days", 4 } } );

	expectLayout( Proto::RD::User::descriptor(), {
		{ "user_id", 1 }, { "full_name", 2 }, { "email", 3 }, { "trading_desk", 4 } } );

	expectLayout( Proto::RD::RecordHeader::descriptor(), {
		{ "uuid", 1 }, { "is_active", 2 }, { "last_updated_ts", 3 }, { "last_updated_by", 4 }, { "version", 5 } } );
}

TEST( SchemaBaselineTest, RefDataCommandLayouts )
{
	expectLayout( Proto::RD::Cmd::UpsertCurrency::descriptor(), {
		{ "target_uuid", 1 }, { "currency", 2 }, { "updated_by", 3 }, { "expected_version", 4 } } );

	expectLayout( Proto::RD::Cmd::DeactivateCurrency::descriptor(), {
		{ "target_uuid", 1 }, { "updated_by", 2 }, { "expected_version", 3 } } );
}

TEST( SchemaBaselineTest, MktDataEntityLayoutsUseExplicitIds )
{
	expectLayout( Proto::MD::FXRate::descriptor(), {
		{ "mid", 1 }, { "bid", 2 }, { "ask", 3 } } );

	expectLayout( Proto::MD::EQPrice::descriptor(), {
		{ "last", 1 }, { "bid", 2 }, { "ask", 3 }, { "open", 4 }, { "close", 5 }, { "volume", 6 }, { "vwap", 7 } } );

	expectLayout( Proto::MD::RecordHeader::descriptor(), {
		{ "id", 1 }, { "asof_ts", 2 }, { "is_active", 3 }, { "last_updated_ts", 4 }, { "last_updated_by", 5 } } );

	expectLayout( Proto::MD::FXRateRecordMessage::descriptor(), {
		{ "record", 1 }, { "mkt_name", 2 } } );
}

TEST( SchemaBaselineTest, RecordCollectionTagsAreEntityIds )
{
	expectLayout( Proto::MD::RecordCollection::descriptor(), {
		{ "fx_rates", 1 }, { "eq_prices", 2 } } );
}

// ---------------------------------------------------------------------------
// Explicit presence: absent required fields are rejected, zero values are not
// ---------------------------------------------------------------------------

TEST( SchemaBaselineTest, AbsentRequiredFieldIsRejected )
{
	Proto::RD::Currency proto;
	proto.set_ccy_id( "GBP" );
	proto.set_decimal_places( 2 );
	proto.set_settlement_days( 2 );
	// 'name' deliberately not set

	EXPECT_THROW( (void)Proto::RD::fromProto( proto ), ARQException );
	EXPECT_THROW( (void)Proto::RD::fromProto( Proto::RD::Currency( proto ) ), ARQException );

	Proto::MD::EQPrice eqProto;
	eqProto.set_last( 1.0 );
	eqProto.set_bid( 1.0 );
	eqProto.set_ask( 1.0 );
	eqProto.set_open( 1.0 );
	eqProto.set_close( 1.0 );
	// 'volume' deliberately not set; 'vwap' is optional so may be absent

	EXPECT_THROW( (void)Proto::MD::fromProto( eqProto ), ARQException );
}

TEST( SchemaBaselineTest, ZeroValuesAreDistinguishedFromAbsence )
{
	RD::Currency input;
	input.ccyID          = "JPY";
	input.name           = "Japanese Yen";
	input.decimalPlaces  = 0;
	input.settlementDays = 0;

	Proto::RD::Currency proto;
	Proto::RD::toProto( input, &proto );

	// Zero values are explicitly present on the wire
	EXPECT_TRUE( proto.has_decimal_places() );
	EXPECT_TRUE( proto.has_settlement_days() );

	Proto::RD::Currency reparsed;
	ASSERT_TRUE( reparsed.ParseFromString( proto.SerializeAsString() ) );
	EXPECT_TRUE( reparsed.has_decimal_places() );

	const RD::Currency output = Proto::RD::fromProto( reparsed );
	EXPECT_EQ( output.decimalPlaces, 0 );
	EXPECT_EQ( output.settlementDays, 0 );
}

TEST( SchemaBaselineTest, DeclarationOrderDoesNotAffectFieldNumbers )
{
	// Fields are emitted in id order regardless of the TOML declaration order; a payload built
	// purely by field number must decode into the expected members.
	Proto::MD::FXRate proto;
	const google::protobuf::Reflection* const refl = proto.GetReflection();
	const google::protobuf::Descriptor* const desc = proto.GetDescriptor();
	refl->SetDouble( &proto, desc->FindFieldByNumber( 3 ), 1.30 );
	refl->SetDouble( &proto, desc->FindFieldByNumber( 1 ), 1.25 );
	refl->SetDouble( &proto, desc->FindFieldByNumber( 2 ), 1.20 );

	const MD::FXRate output = Proto::MD::fromProto( proto );
	EXPECT_DOUBLE_EQ( output.mid, 1.25 );
	EXPECT_DOUBLE_EQ( output.bid, 1.20 );
	EXPECT_DOUBLE_EQ( output.ask, 1.30 );
}

// ---------------------------------------------------------------------------
// RefData UUIDs are carried only by the record header / command target
// ---------------------------------------------------------------------------

TEST( SchemaBaselineTest, RefDataRecordTakesUUIDFromHeader )
{
	Proto::RD::ProtobufTypeSerialiser_RDRecord<RD::Currency> serialiser;
	RD::Record<RD::Currency> input;
	input.header.uuid          = makeUUID( 9 );
	input.header.lastUpdatedBy = "alice";
	input.data.uuid            = input.header.uuid;
	input.data.ccyID           = "EUR";
	input.data.name            = "Euro";
	input.data.decimalPlaces   = 2;
	input.data.settlementDays  = 2;

	const Buffer buffer = serialiser.serialise( input );

	RD::Record<RD::Currency> output;
	serialiser.deserialise( buffer, output );
	EXPECT_EQ( output.data.uuid, input.header.uuid );
}

TEST( SchemaBaselineTest, RefDataRecordWithMismatchedUUIDsIsRejected )
{
	Proto::RD::ProtobufTypeSerialiser_RDRecord<RD::Currency> serialiser;
	RD::Record<RD::Currency> input;
	input.header.uuid = makeUUID( 1 );
	input.data.uuid   = makeUUID( 2 );

	EXPECT_THROW( (void)serialiser.serialise( input ), ARQException );
}

TEST( SchemaBaselineTest, RefDataUpsertTakesUUIDFromTargetAndRejectsMismatch )
{
	Proto::RD::Cmd::ProtobufTypeSerialiser_RDCmdUpsert<RD::User> serialiser;
	RD::Cmd::Upsert<RD::User> input;
	input.targetUUID    = makeUUID( 5 );
	input.data.uuid     = input.targetUUID;
	input.data.userID   = "jdoe";
	input.data.fullName = "Jane Doe";
	input.data.email    = "jane@example.test";
	input.updatedBy     = "admin";

	const Buffer buffer = serialiser.serialise( input );
	RD::Cmd::Upsert<RD::User> output;
	serialiser.deserialise( buffer, output );
	EXPECT_EQ( output.data.uuid, input.targetUUID );

	input.data.uuid = makeUUID( 6 );
	EXPECT_THROW( (void)serialiser.serialise( input ), ARQException );
}

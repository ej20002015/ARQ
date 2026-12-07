#include <ARQProtobuf/misc_type_proto_converters.h>

#include <ARQProtobuf/field_presence.h>
#include <ARQUtils/enum.h>

namespace ARQ::Proto
{

void toProto( const ARQ::ID::UUID& arqObj, ID::UUID* const protoObj )
{
	protoObj->set_id( arqObj.toString() );
}

ARQ::ID::UUID fromProto( const ID::UUID& protoObj )
{
	requireField( protoObj.has_id(), "UUID", "id" );
	return ARQ::ID::UUID::fromString( protoObj.id() );
}

namespace RD
{

void toProto( const ARQ::RD::CommandResponse& arqObj, RefDataCommandResponse* const protoObj )
{
	ARQ::Proto::toProto( arqObj.corrID, protoObj->mutable_corr_id() );

	protoObj->set_status( Enum::enum_integer( arqObj.status ) );
	if( arqObj.message )
		protoObj->set_message( *arqObj.message );
}

ARQ::RD::CommandResponse fromProto( const RefDataCommandResponse& protoObj )
{
	ARQ::RD::CommandResponse arqObj;

	arqObj.corrID = ARQ::Proto::fromProto( protoObj.corr_id() );

	const auto statusOpt = Enum::enum_cast<ARQ::RD::CommandResponse::Status>( protoObj.status() );
	if( statusOpt )
		arqObj.status = statusOpt.value();
	else
		throw ARQException( std::format( "Cannot create RefDataCommandResponse from protoObj - status integer [{}] not a value in RefDataCommandResponse::Status enum", protoObj.status() ) );

	if( protoObj.has_message() )
		arqObj.message = protoObj.message();

	return arqObj;
}

}

void toProto( const ARQ::StreamTopicPartitionOffset& arqObj, StreamTopicPartitionOffset* const protoObj )
{
	auto* protoTp = protoObj->mutable_topic_partition();
	protoTp->set_topic( arqObj.tp.first );
	protoTp->set_partition( arqObj.tp.second );
	protoObj->set_offset( arqObj.offset );
}

ARQ::StreamTopicPartitionOffset fromProto( const StreamTopicPartitionOffset& protoObj )
{
	requireField( protoObj.has_topic_partition(), "StreamTopicPartitionOffset", "topic_partition" );
	requireField( protoObj.topic_partition().has_topic(), "StreamTopicPartition", "topic" );
	requireField( protoObj.topic_partition().has_partition(), "StreamTopicPartition", "partition" );
	requireField( protoObj.has_offset(), "StreamTopicPartitionOffset", "offset" );

	ARQ::StreamTopicPartitionOffset arqObj;

	arqObj.tp.first = protoObj.topic_partition().topic();
	arqObj.tp.second = protoObj.topic_partition().partition();
	arqObj.offset = protoObj.offset();

	return arqObj;
}

}

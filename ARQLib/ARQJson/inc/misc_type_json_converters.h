#pragma once

#include <ARQJson/json_converters.h>
#include <ARQCore/refdata_command_manager.h>
#include <ARQCore/streaming_service_interface.h>
#include <ARQUtils/enum.h>

namespace ARQ
{

template<typename BasicJsonType>
void to_json( BasicJsonType& j, const StreamTopicPartitionOffset& tpo )
{
	j = BasicJsonType::object();
	j["tp"] = { { "topic", tpo.tp.first }, { "partition", tpo.tp.second } };
	j["offset"] = tpo.offset;
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, StreamTopicPartitionOffset& tpo )
{
	BasicJsonType tp;
	JSONSer::readRequired( j, "tp", tp );
	JSONSer::readRequired( tp, "topic", tpo.tp.first );
	JSONSer::readRequired( tp, "partition", tpo.tp.second );
	JSONSer::readRequired( j, "offset", tpo.offset );
}

namespace RD
{

// The status is written by name
template<typename BasicJsonType>
void to_json( BasicJsonType& j, const CommandResponse& resp )
{
	j = BasicJsonType::object();
	j["corrID"]  = resp.corrID;
	j["status"]  = Enum::enum_name( resp.status );
	j["message"] = resp.message;
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, CommandResponse& resp )
{
	JSONSer::readRequired( j, "corrID", resp.corrID );

	std::string status;
	JSONSer::readRequired( j, "status", status );
	const auto statusOpt = Enum::enum_cast<CommandResponse::Status>( status );
	if( !statusOpt )
		throw ARQException( std::format( "JSON: '{}' is not a CommandResponse status", status ) );
	resp.status = *statusOpt;

	JSONSer::readOptional( j, "message", resp.message );
}

}

}

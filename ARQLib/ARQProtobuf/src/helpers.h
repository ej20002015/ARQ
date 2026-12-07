#pragma once

#include <ARQUtils/buffer.h>
#include <ARQUtils/error.h>

#include <format>
#include <string_view>

namespace ARQ::Proto
{

template<typename ProtoType>
Buffer serialiseToBuffer( const ProtoType& protoObj )
{
	Buffer buf( protoObj.ByteSizeLong() );
	protoObj.SerializeToArray( buf.data.get(), buf.size );
	return buf;
}

/// Throws if a non-optional field is absent from a Protobuf message.
/// Generated messages use explicit presence for every scalar, so an absent field means the writer
/// never set it (e.g. it pre-dates the field), which is distinct from the field holding a zero value.
inline void requireField( const bool hasField, const std::string_view messageName, const std::string_view fieldName )
{
	if( !hasField )
		throw ARQException( std::format( "Cannot convert Protobuf {} - required field [{}] is absent", messageName, fieldName ) );
}

}
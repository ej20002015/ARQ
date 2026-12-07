#pragma once

#include <ARQUtils/error.h>

#include <format>
#include <string_view>

namespace ARQ::Proto
{

inline void requireField( const bool hasField, const std::string_view messageName, const std::string_view fieldName )
{
	if( !hasField )
		throw ARQException( std::format( "Cannot convert Protobuf {} - required field [{}] is absent", messageName, fieldName ) );
}

}

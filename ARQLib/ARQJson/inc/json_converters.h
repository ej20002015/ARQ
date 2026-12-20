#pragma once

#include <ARQUtils/error.h>
#include <ARQUtils/id.h>
#include <ARQUtils/json.h>
#include <ARQUtils/time.h>

#include <chrono>
#include <cstdio>
#include <format>
#include <optional>
#include <string_view>

// JSON conversions for the ARQ types that entity members are built from, plus the field readers the
// generated converters use. A member is written under its C++ name; an absent optional member is null.

namespace ARQ
{

namespace ID
{

template<typename BasicJsonType>
void to_json( BasicJsonType& j, const UUID& uuid )
{
	j = uuid.toString();
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, UUID& uuid )
{
	uuid = UUID::fromString( j.template get<std::string>() );
}

}

namespace Time
{

// ISO 8601 in UTC to the microsecond, e.g. 2024-08-30T06:40:00.123456Z. An unset DateTime is null.
template<typename BasicJsonType>
void to_json( BasicJsonType& j, const DateTime& dateTime )
{
	j = dateTime.isSet() ? BasicJsonType( dateTime.fmtISO8601() ) : BasicJsonType( nullptr );
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, DateTime& dateTime )
{
	if( j.is_null() )
	{
		dateTime = DateTime();
		return;
	}

	const std::string text = j.template get<std::string>();
	int year, month, day, hour, minute, second, micros;
	char zone;
	if( std::sscanf( text.c_str(), "%4d-%2d-%2dT%2d:%2d:%2d.%6d%c", &year, &month, &day, &hour, &minute, &second, &micros, &zone ) != 8 || zone != 'Z' )
		throw ARQException( std::format( "JSON: '{}' is not an ISO 8601 UTC datetime with microseconds", text ) );

	const std::chrono::sys_days days{ std::chrono::year( year ) / month / day };
	const auto sinceEpoch = days.time_since_epoch() + std::chrono::hours( hour ) + std::chrono::minutes( minute )
	                      + std::chrono::seconds( second ) + std::chrono::microseconds( micros );
	dateTime = DateTime( Microseconds( std::chrono::duration_cast<std::chrono::microseconds>( sinceEpoch ).count() ) );
}

}

namespace JSONSer
{

template<typename BasicJsonType, typename T>
void readRequired( const BasicJsonType& j, const std::string_view key, T& out )
{
	const auto it = j.find( typename BasicJsonType::string_t( key ) );
	if( it == j.end() || it->is_null() )
		throw ARQException( std::format( "JSON: required field '{}' is missing", key ) );
	it->get_to( out );
}

// A required field with a declared default takes the default when absent, as the Protobuf readers do
template<typename BasicJsonType, typename T>
void readRequired( const BasicJsonType& j, const std::string_view key, T& out, const T& fallback )
{
	const auto it = j.find( typename BasicJsonType::string_t( key ) );
	if( it == j.end() || it->is_null() )
		out = fallback;
	else
		it->get_to( out );
}

template<typename BasicJsonType, typename T>
void readOptional( const BasicJsonType& j, const std::string_view key, std::optional<T>& out )
{
	const auto it = j.find( typename BasicJsonType::string_t( key ) );
	if( it == j.end() || it->is_null() )
		out.reset();
	else
		out = it->template get<T>();
}

}

}

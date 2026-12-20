#pragma once

#include <ARQCore/serialiser.h>
#include <ARQUtils/error.h>
#include <ARQUtils/json.h>

#include <cstring>
#include <format>

namespace ARQ::JSONSer
{

// Serialises any type with to_json/from_json as compact UTF-8 JSON, keys in member order
template<typename T>
class JSONTypeSerialiser : public ISerialisableType<T>
{
public:
	Buffer serialise( const T& obj ) const override
	{
		const std::string text = OrderedJSON( obj ).dump();
		Buffer buf( text.size() );
		std::memcpy( buf.data.get(), text.data(), text.size() );
		return buf;
	}

	void deserialise( const BufferView buf, T& objOut ) const override
	{
		try
		{
			OrderedJSON::parse( reinterpret_cast<const char*>( buf.data ), reinterpret_cast<const char*>( buf.data ) + buf.size ).get_to( objOut );
		}
		catch( const nlohmann::json::exception& e )
		{
			throw ARQException( std::format( "JSON: cannot deserialise: {}", e.what() ) );
		}
	}
};

}

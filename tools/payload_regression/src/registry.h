#pragma once

#include <ARQCore/serialiser.h>
#include <ARQUtils/error.h>
#include <ARQUtils/json.h>

#include <format>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <string_view>

namespace ARQ::PayloadRegression
{

// How the payloads of one type are read and written, with the type erased
struct Codec
{
	std::function<OrderedJSON( BufferView )>    decode; // .bin -> the current value, as JSON in member order
	std::function<Buffer( const OrderedJSON& )> encode; // JSON -> .bin
};

// Maps each payload type's directory under etc/payloads (e.g. refdata/User/Record) to its codec
class Registry
{
public:
	Registry();

	template<typename T>
	void add( std::string path );

	[[nodiscard]] const Codec* find( std::string_view path ) const;

private:
	std::shared_ptr<Serialiser>                 m_protobuf;
	std::shared_ptr<Serialiser>                 m_json;
	std::map<std::string, Codec, std::less<>> m_codecs;
};

template<typename T>
void Registry::add( std::string path )
{
	Codec codec{
		.decode = [protobuf = m_protobuf, json = m_json]( const BufferView bytes )
		{
			const Buffer text  = json->serialise( protobuf->deserialise<T>( bytes ) );
			const char*  begin = reinterpret_cast<const char*>( text.data.get() );
			return OrderedJSON::parse( begin, begin + text.size );
		},
		.encode = [protobuf = m_protobuf, json = m_json]( const OrderedJSON& value )
		{
			const std::string text = value.dump();
			return protobuf->serialise( json->deserialise<T>( BufferView( text.data(), text.size() ) ) );
		}
	};

	if( !m_codecs.emplace( path, std::move( codec ) ).second )
		throw ARQException( std::format( "Payload type {} is registered twice", path ) );
}

// Every payload type: the generated ones (gen_*_payloads.cpp) and the hand-written ones (registry.cpp)
Registry makeRegistry();

void addRefDataPayloads( Registry& registry );
void addMktDataPayloads( Registry& registry );

}

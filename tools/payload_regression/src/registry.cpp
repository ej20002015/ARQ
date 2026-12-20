#include "registry.h"

#include <ARQCore/refdata_command_manager.h>
#include <ARQMarket/mktdata_live_store.h>

namespace ARQ::PayloadRegression
{

Registry::Registry()
	: m_protobuf( SerialiserFactory::inst().create( SerialiserFactory::SerialiserImpl::Protobuf ) )
	, m_json( SerialiserFactory::inst().create( SerialiserFactory::SerialiserImpl::JSON ) )
{}

const Codec* Registry::find( const std::string_view path ) const
{
	const auto it = m_codecs.find( path );
	return it == m_codecs.end() ? nullptr : &it->second;
}

Registry makeRegistry()
{
	Registry registry;
	addRefDataPayloads( registry );
	addMktDataPayloads( registry );

	// Hand-written types: their cases are authored by hand under etc/payloads/misc/<Type>/<revision>/
	registry.add<RD::CommandResponse>( "misc/CommandResponse" );
	registry.add<MD::MarketUpdateBatch>( "misc/MarketUpdateBatch" );

	return registry;
}

}

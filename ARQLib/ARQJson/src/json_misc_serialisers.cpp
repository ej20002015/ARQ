#include "json_type_serialiser.h"
#include "type_serialisers.h"

#include <ARQJson/md_market_json_converters.h>
#include <ARQJson/misc_type_json_converters.h>

namespace ARQ::JSONSer
{

void registerMiscSerialisers( Serialiser& serialiser )
{
	serialiser.registerHandler<RD::CommandResponse>( std::make_unique<JSONTypeSerialiser<RD::CommandResponse>>() );
	serialiser.registerHandler<MD::MarketUpdateBatch>( std::make_unique<JSONTypeSerialiser<MD::MarketUpdateBatch>>() );
}

}

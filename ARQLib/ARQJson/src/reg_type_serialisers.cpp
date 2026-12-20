#include <ARQJson/reg_type_serialisers.h>

#include "type_serialisers.h"

namespace ARQ::JSONSer
{

void registerTypeSerialisers( Serialiser* const serialiserPtr )
{
	registerRefDataSerialisers( *serialiserPtr );
	registerMktDataSerialisers( *serialiserPtr );
	registerMiscSerialisers( *serialiserPtr );
}

}

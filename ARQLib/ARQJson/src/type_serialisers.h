#pragma once

#include <ARQCore/serialiser.h>

namespace ARQ::JSONSer
{

void registerRefDataSerialisers( Serialiser& serialiser );
void registerMktDataSerialisers( Serialiser& serialiser );
void registerMiscSerialisers( Serialiser& serialiser );

}

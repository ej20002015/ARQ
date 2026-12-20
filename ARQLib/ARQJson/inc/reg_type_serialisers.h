#pragma once
#include <ARQJson/dll.h>

#include <ARQCore/serialiser.h>

namespace ARQ::JSONSer
{

extern "C" ARQJson_API void registerTypeSerialisers( Serialiser* const serialiserPtr );

}

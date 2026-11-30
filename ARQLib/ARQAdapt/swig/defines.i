#pragma once

#define ARQCore_API
#define ARQAdapt_API

#ifdef SWIGPYTHON
// Keep Python proxy classes at module scope when shared interfaces move C# types.
#undef %nspacemove
#define %nspacemove(NAMESPACE) %feature("nspace", "0")
#endif

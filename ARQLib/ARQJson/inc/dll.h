#pragma once

#ifdef _WIN32
	#ifdef ARQJson_EXPORTS
		#define ARQJson_API __declspec( dllexport )
	#else
		#define ARQJson_API __declspec( dllimport )
	#endif
#else
	#ifdef __GNUC__
		#define ARQJson_API __attribute__( ( visibility( "default" ) ) )
	#else
		#define ARQJson_API
	#endif
#endif
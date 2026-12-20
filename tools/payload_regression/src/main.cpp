#include "registry.h"
#include "runner.h"

#include <ARQCore/lib.h>
#include <ARQUtils/cfg_wrangler.h>
#include <ARQUtils/error.h>

#include <iostream>

using namespace ARQ;
using namespace ARQ::PayloadRegression;

int main( int argc, char* argv[] )
{
	Options     options;
	std::string root = options.root.string();

	Cfg::ConfigWrangler cfg( "Checks that stored Protobuf payloads still decode to their reviewed .expected.json", "payload_regression" );
	cfg.addEnum( options.mode, "--mode",   "check: decode every case and compare with its .expected.json; "
	                                       "write: create the .bin of every pending case (one with only an .expected.json) from its JSON; "
	                                       "accept: show and take each changed .expected.json" );
	cfg.add( root,             "--root",   "The repository root" );
	cfg.add( options.filters,  "--filter", "Comma-separated paths under etc/payloads to limit to: a kind, type, revision or case" );

	LibGuard guard( argc, argv, cfg );
	options.root = root;

	try
	{
		return run( makeRegistry(), options );
	}
	catch( const ARQException& e )
	{
		std::cerr << "payload_regression: " << e.what() << "\n";
		return 2;
	}
	catch( const std::exception& e )
	{
		std::cerr << "payload_regression: " << e.what() << "\n";
		return 2;
	}
}

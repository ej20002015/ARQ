#include "runner.h"

#include <ARQUtils/error.h>

#include <algorithm>
#include <format>
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
#include <set>

namespace fs = std::filesystem;

namespace ARQ::PayloadRegression
{

namespace
{

constexpr std::string_view PAYLOADS_DIR  = "tools/payload_regression/etc/payloads";
constexpr std::string_view BIN_EXT       = ".bin";
constexpr std::string_view EXPECTED_EXT  = ".expected.json";

std::string readFile( const fs::path& path )
{
	std::ifstream in( path, std::ios::binary );
	if( !in )
		throw ARQException( std::format( "Cannot read {}", path.generic_string() ) );
	return std::string( std::istreambuf_iterator<char>( in ), {} );
}

void writeFile( const fs::path& path, const std::string_view contents )
{
	std::ofstream out( path, std::ios::binary | std::ios::trunc );
	out.write( contents.data(), static_cast<std::streamsize>( contents.size() ) );
	if( !out )
		throw ARQException( std::format( "Cannot write {}", path.generic_string() ) );
}

std::string pretty( const OrderedJSON& json )
{
	return json.dump( 2 ) + "\n";
}

// Key order is presentation only, so comparisons ignore it
JSON unordered( const OrderedJSON& json )
{
	return JSON::parse( json.dump() );
}

bool startsWithPath( const std::string_view path, const std::string_view prefix )
{
	return path.starts_with( prefix ) && ( path.size() == prefix.size() || path[prefix.size()] == '/' || prefix.ends_with( '/' ) );
}

// One test case: <type>/<revision>/<name>.bin and its <name>.expected.json; pending until the .bin exists
struct Case
{
	std::string id;   // <type>/<revision>/<name>
	std::string type; // e.g. refdata/User/Record
	bool        hasBin      = false;
	bool        hasExpected = false;
};

class Runner
{
public:
	Runner( const Registry& registry, const Options& options )
		: m_registry( registry )
		, m_options( options )
		, m_payloadsDir( options.root / PAYLOADS_DIR )
	{}

	int run()
	{
		if( !fs::is_directory( m_payloadsDir ) )
			throw ARQException( std::format( "{} not found: is {} the repository root? (use --root)", PAYLOADS_DIR, m_options.root.generic_string() ) );

		for( const Case& c : findCases() )
		{
			if( !selected( c.id ) )
				continue;

			const Codec* codec = m_registry.find( c.type );
			if( !codec )
			{
				if( m_unknownTypes.insert( c.type ).second )
					fail( c.type, "has no registered type (add it to the registry, or delete the directory if the type is retired)" );
				continue;
			}

			switch( m_options.mode )
			{
				case Mode::check:  check( c, *codec );  break;
				case Mode::write:  write( c, *codec );  break;
				case Mode::accept: accept( c, *codec ); break;
			}
		}

		std::cout << std::format( "\n{} passed, {} failed, {} written\n", m_passed, m_failed, m_written );
		return m_failed == 0 ? 0 : 1;
	}

private:
	std::vector<Case> findCases()
	{
		std::map<std::string, Case> cases;
		for( const auto& entry : fs::recursive_directory_iterator( m_payloadsDir ) )
		{
			if( !entry.is_regular_file() )
				continue;

			const std::string rel = fs::relative( entry.path(), m_payloadsDir ).generic_string();
			std::string_view  id  = rel;
			const bool isBin      = id.ends_with( BIN_EXT );
			const bool isExpected = id.ends_with( EXPECTED_EXT );
			if( isBin )
				id.remove_suffix( BIN_EXT.size() );
			else if( isExpected )
				id.remove_suffix( EXPECTED_EXT.size() );

			const size_t nameSep     = id.rfind( '/' );
			const size_t revisionSep = nameSep == std::string_view::npos ? nameSep : id.rfind( '/', nameSep - 1 );
			if( !( isBin || isExpected ) || revisionSep == std::string_view::npos || revisionSep == 0 )
			{
				if( selected( rel ) )
					fail( rel, std::format( "is not a test case: expected <type>/<revision>/<name>{} or {}", BIN_EXT, EXPECTED_EXT ) );
				continue;
			}

			Case& c = cases[std::string( id )];
			c.id    = id;
			c.type  = id.substr( 0, revisionSep );
			c.hasBin      |= isBin;
			c.hasExpected |= isExpected;
		}

		std::vector<Case> sorted;
		for( auto& [_, c] : cases )
			sorted.push_back( std::move( c ) );
		return sorted;
	}

	// A filter selects a directory or file by its path under etc/payloads
	bool selected( const std::string_view id ) const
	{
		return m_options.filters.empty() || std::ranges::any_of( m_options.filters, [&]( const std::string& filter )
		{
			return startsWithPath( id, filter ) || filter == std::format( "{}{}", id, BIN_EXT ) || filter == std::format( "{}{}", id, EXPECTED_EXT );
		} );
	}

	fs::path binPath( const Case& c ) const      { return m_payloadsDir / ( c.id + std::string( BIN_EXT ) ); }
	fs::path expectedPath( const Case& c ) const { return m_payloadsDir / ( c.id + std::string( EXPECTED_EXT ) ); }

	// Decodes the case's .bin with the current code; on failure reports it and returns nothing
	std::optional<OrderedJSON> decode( const Case& c, const Codec& codec )
	{
		try
		{
			const std::string bytes = readFile( binPath( c ) );
			return codec.decode( BufferView( bytes.data(), bytes.size() ) );
		}
		catch( const ARQException& e )
		{
			fail( c.id, std::format( "does not decode: {}", e.what() ) );
		}
		catch( const std::exception& e )
		{
			fail( c.id, std::format( "does not decode: {}", e.what() ) );
		}
		return std::nullopt;
	}

	std::optional<JSON> readExpected( const Case& c )
	{
		try
		{
			return JSON::parse( readFile( expectedPath( c ) ) );
		}
		catch( const std::exception& e )
		{
			fail( c.id, std::format( "has an unreadable {}: {}", EXPECTED_EXT, e.what() ) );
		}
		return std::nullopt;
	}

	void check( const Case& c, const Codec& codec )
	{
		if( !c.hasExpected )
		{
			fail( c.id, std::format( "has a {} but no {} (run with --mode accept to create it)", BIN_EXT, EXPECTED_EXT ) );
			return;
		}
		if( !c.hasBin )
		{
			fail( c.id, std::format( "is pending: it has no {} yet (run with --mode write)", BIN_EXT ) );
			return;
		}

		const std::optional<OrderedJSON> actual   = decode( c, codec );
		const std::optional<JSON>        expected = actual ? readExpected( c ) : std::nullopt;
		if( !actual || !expected )
			return;

		if( unordered( *actual ) == *expected )
		{
			++m_passed;
			return;
		}
		fail( c.id, std::format( "decodes differently from its {}:", EXPECTED_EXT ) );
		printDiff( *expected, unordered( *actual ) );
	}

	// Freezes a pending case: its JSON is read with the current code and stored as Protobuf bytes.
	// The bytes must decode back to the same JSON, so a field the JSON reader ignored or defaulted is caught here.
	void write( const Case& c, const Codec& codec )
	{
		if( c.hasBin )
			return;

		try
		{
			const OrderedJSON authored = OrderedJSON::parse( readFile( expectedPath( c ) ) );
			const Buffer      bytes    = codec.encode( authored );
			const JSON        readBack = unordered( codec.decode( BufferView( bytes.data.get(), bytes.size ) ) );
			if( readBack != unordered( authored ) )
			{
				fail( c.id, std::format( "does not read back as written; fix its {} (every field must be given, null for an absent optional):", EXPECTED_EXT ) );
				printDiff( unordered( authored ), readBack );
				return;
			}

			writeFile( binPath( c ), std::string_view( reinterpret_cast<const char*>( bytes.data.get() ), bytes.size ) );
			std::cout << "wrote   " << c.id << BIN_EXT << "\n";
			++m_written;
		}
		catch( const ARQException& e )
		{
			fail( c.id, std::format( "cannot be written: {}", e.what() ) );
		}
		catch( const std::exception& e )
		{
			fail( c.id, std::format( "cannot be written: {}", e.what() ) );
		}
	}

	void accept( const Case& c, const Codec& codec )
	{
		if( !c.hasBin )
			return;

		const std::optional<OrderedJSON> actual = decode( c, codec );
		if( !actual )
			return;

		if( c.hasExpected )
		{
			const std::optional<JSON> expected = readExpected( c );
			if( expected && *expected == unordered( *actual ) )
			{
				++m_passed;
				return;
			}
			std::cout << "accept  " << c.id << EXPECTED_EXT << "\n";
			if( expected )
				printDiff( *expected, unordered( *actual ) );
		}
		else
			std::cout << "accept  " << c.id << EXPECTED_EXT << " (new)\n";

		writeFile( expectedPath( c ), pretty( *actual ) );
		++m_written;
	}

	void fail( const std::string_view id, const std::string_view why )
	{
		std::cout << "FAILED  " << id << " " << why << "\n";
		++m_failed;
	}

	static void printDiff( const JSON& expected, const JSON& actual )
	{
		for( const JSON& op : JSON::diff( expected, actual ) )
		{
			const std::string path = op["path"].get<std::string>();
			const std::string kind = op["op"].get<std::string>();
			if( kind == "replace" )
				std::cout << std::format( "    {}: {} -> {}\n", path, expected.at( JSON::json_pointer( path ) ).dump(), op["value"].dump() );
			else if( kind == "add" )
				std::cout << std::format( "    {}: (absent) -> {}\n", path, op["value"].dump() );
			else if( kind == "remove" )
				std::cout << std::format( "    {}: {} -> (absent)\n", path, expected.at( JSON::json_pointer( path ) ).dump() );
		}
	}

	const Registry& m_registry;
	const Options&  m_options;
	const fs::path  m_payloadsDir;

	std::set<std::string> m_unknownTypes;

	int m_passed  = 0;
	int m_failed  = 0;
	int m_written = 0;
};

}

int run( const Registry& registry, const Options& options )
{
	return Runner( registry, options ).run();
}

}

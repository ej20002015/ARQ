#pragma once

#include "registry.h"

#include <filesystem>
#include <string>
#include <vector>

namespace ARQ::PayloadRegression
{

enum class Mode
{
	check,
	write,
	accept
};

struct Options
{
	Mode                     mode = Mode::check;
	std::filesystem::path    root = ".";
	std::vector<std::string> filters; // paths under etc/payloads to limit to; empty selects everything
};

// Returns the process exit code: 0 when every selected case passed or was written
int run( const Registry& registry, const Options& options );

}

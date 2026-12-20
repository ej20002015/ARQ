#pragma once

#include <ARQJson/md_entity_json_converters.h>
#include <ARQMarket/market.h>
#include <ARQMarket/mktdata_live_store.h>
#include <ARQJson/misc_type_json_converters.h>

#include <string>

namespace ARQ::MD
{

// One array of records per entity, keyed by entity name. Every entity is written, empty or not;
// an entity missing on read has no records.
template<typename BasicJsonType>
void to_json( BasicJsonType& j, const RecordCollection& records )
{
	j = BasicJsonType::object();
	records.visitVectors( [&]<c_MktData T>( const std::vector<Record<T>>& vec )
	{
		j[std::string( Traits<T>::name() )] = vec;
	} );
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, RecordCollection& records )
{
	records.visitVectors( [&]<c_MktData T>( std::vector<Record<T>>& vec )
	{
		const auto it = j.find( std::string( Traits<T>::name() ) );
		if( it != j.end() && !it->is_null() )
			it->get_to( vec );
	} );
}

template<typename BasicJsonType>
void to_json( BasicJsonType& j, const MarketUpdateBatch& batch )
{
	j = BasicJsonType::object();
	j["marketName"]     = batch.marketName.str();
	j["records"]        = batch.records;
	j["sourcePosition"] = batch.sourcePosition;
}

template<typename BasicJsonType>
void from_json( const BasicJsonType& j, MarketUpdateBatch& batch )
{
	std::string marketName;
	JSONSer::readRequired( j, "marketName", marketName );
	batch.marketName = MarketName::fromStr( marketName );
	JSONSer::readRequired( j, "records", batch.records );
	JSONSer::readRequired( j, "sourcePosition", batch.sourcePosition );
}

}

#pragma once

#include <ARQAdapt/ARQCore/ad_refdata_repository.h>
#include <ARQCore/refdata_builders.h>

namespace ARQ::RD
{

class RepositoryBuilder_Adapter
{
public:
	RepositoryBuilder_Adapter& fromSource( const char* dsh )
	{
		m_builder.fromSource( dsh );
		return *this;
	}

	[[nodiscard]] Repository_Adapter* build()
	{
		return new Repository_Adapter( m_builder.build() );
	}

private:
	RepositoryBuilder m_builder;
};

class LiveRepositoryBuilder_Adapter
{
public:
	LiveRepositoryBuilder_Adapter& fromSource( const char* dsh )
	{
		m_builder.fromSource( dsh );
		return *this;
	}

	LiveRepositoryBuilder_Adapter& withMessagingFeed( const char* dsh )
	{
		m_builder.withMessagingFeed( dsh );
		return *this;
	}

	[[nodiscard]] LiveRepository_Adapter* build()
	{
		return new LiveRepository_Adapter( m_builder.build() );
	}

private:
	LiveRepositoryBuilder m_builder;
};

}

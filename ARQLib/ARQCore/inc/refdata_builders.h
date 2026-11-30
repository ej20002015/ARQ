#pragma once
#include <ARQCore/dll.h>

#include <ARQCore/refdata_live.h>

#include <memory>
#include <string>
#include <string_view>

namespace ARQ::RD
{

template<typename Derived>
class BaseRepositoryBuilder
{
public:
	Derived& fromSource( const std::string_view rdSourceDSH )
	{
		m_rdSourceDSH = rdSourceDSH;
		return static_cast<Derived&>( *this );
	}

protected:
	std::string m_rdSourceDSH;
};

class RepositoryBuilder : public BaseRepositoryBuilder<RepositoryBuilder>
{
public:
	[[nodiscard]] ARQCore_API std::shared_ptr<Repository> build();
};

class LiveRepositoryBuilder : public BaseRepositoryBuilder<LiveRepositoryBuilder>
{
public:
	ARQCore_API LiveRepositoryBuilder& withMessagingFeed( std::string_view msgSvcDSH );
	[[nodiscard]] ARQCore_API std::shared_ptr<LiveRepository> build();

private:
	std::string m_msgSvcDSH;
};

}

#include <ARQCore/refdata_builders.h>

namespace ARQ::RD
{

std::shared_ptr<Repository> RepositoryBuilder::build()
{
	if( m_rdSourceDSH.empty() )
		throw ARQException( "Cannot build a repository without specifying a reference-data source" );

	return std::make_shared<Repository>( m_rdSourceDSH );
}

LiveRepositoryBuilder& LiveRepositoryBuilder::withMessagingFeed( const std::string_view msgSvcDSH )
{
	m_msgSvcDSH = msgSvcDSH;
	return *this;
}

std::shared_ptr<LiveRepository> LiveRepositoryBuilder::build()
{
	if( m_rdSourceDSH.empty() )
		throw ARQException( "Cannot build a live repository without specifying a reference-data source" );
	if( m_msgSvcDSH.empty() )
		throw ARQException( "Cannot build a live repository without specifying a messaging feed" );

	auto repository = std::make_shared<Repository>( m_rdSourceDSH );
	auto updater    = LiveRefDataUpdater::create( std::move( repository ), m_msgSvcDSH );
	return std::make_shared<LiveRepository>( std::move( updater ) );
}

}

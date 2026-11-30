#include <ARQCore/refdata_live.h>

#include <ARQCore/refdata_meta.h>

#include <algorithm>

namespace ARQ::RD
{

LiveRefDataUpdater::~LiveRefDataUpdater()
{
	if( m_running.load( std::memory_order_acquire ) )
		stop();
}

void LiveRefDataUpdater::start()
{
	if( m_running.load( std::memory_order_acquire ) )
		return;

	m_msgSub = m_msgSvc->subscribe( UPDATE_TOPIC, [owner = weak_from_this()] ( Message&& msg )
	{
		if( auto updater = owner.lock() )
			updater->onMsg( std::move( msg ) );
	}, "Live Reference Data Updater" );

	m_running.store( true, std::memory_order_release );
	m_workerThread = std::thread( [this] { processEntityUpdates(); } );
}

void LiveRefDataUpdater::stop()
{
	if( !m_running.load( std::memory_order_acquire ) )
		return;

	if( m_msgSub )
		m_msgSub->unsubscribe();

	{
		std::lock_guard<std::mutex> lg( m_entitiesToUpdateMutex );
		m_running.store( false, std::memory_order_release );
	}
	m_entitiesToUpdateCV.notify_one();
	if( m_workerThread.joinable() )
		m_workerThread.join();
}

void LiveRefDataUpdater::onMsg( Message&& msg )
{
	std::string_view entityName( msg.data.getDataPtrAs<const char*>(), msg.data.size );
	const auto it = std::find( RD::Meta::getAllNames().begin(), RD::Meta::getAllNames().end(), entityName );
	if( it == RD::Meta::getAllNames().end() )
		Log( Module::CORE ).error( "LiveRefDataUpdater::onMsg() received a message on topic [{}] with an unknown entity name [{}]", UPDATE_TOPIC, entityName );
	else
	{
		std::lock_guard<std::mutex> lg( m_entitiesToUpdateMutex );
		m_entitiesToUpdate.emplace( *it );
		m_entitiesToUpdateCV.notify_one();
	}
}

void LiveRefDataUpdater::processEntityUpdates()
{
	while( m_running.load( std::memory_order_acquire ) )
	{
		std::set<std::string_view> entitiesToUpdate;
		{
			std::unique_lock<std::mutex> ul( m_entitiesToUpdateMutex );
			m_entitiesToUpdateCV.wait( ul, [this]
			{
				return !m_running.load( std::memory_order_acquire ) || !m_entitiesToUpdate.empty();
			} );

			entitiesToUpdate.swap( m_entitiesToUpdate );
		}

		for( const auto& entityName : entitiesToUpdate )
		{
			try
			{
				RD::dispatch( entityName, [this] <c_RefData T> ()
				{
					m_repository->reload<T>();
				} );
			}
			catch( const ARQException& e )
			{
				Log( Module::CORE ).error( e, "LiveRefDataUpdater: Error when attempting to update Reference Data for entity [{}]", entityName );
			}
		}
	}
}

}

#pragma once
#include <ARQCore/dll.h>

#include <ARQCore/refdata_repository.h>
#include <ARQCore/messaging_service.h>
#include <ARQCore/refdata_entities.h>

#include <condition_variable>
#include <cstdint>
#include <memory>
#include <mutex>
#include <set>
#include <thread>
#include <utility>

namespace ARQ::RD
{

class LiveRefDataUpdater : public std::enable_shared_from_this<LiveRefDataUpdater>
{
public:
	[[nodiscard]] static ARQCore_API std::shared_ptr<LiveRefDataUpdater> create( std::shared_ptr<Repository> repository, std::string_view msgSvcDSH )
	{
		return std::shared_ptr<LiveRefDataUpdater>( new LiveRefDataUpdater( std::move( repository ), msgSvcDSH ) );
	}

	ARQCore_API ~LiveRefDataUpdater();

	ARQCore_API void start();
	ARQCore_API void stop();

	[[nodiscard]] const std::shared_ptr<Repository>& repository() const { return m_repository; }

	static constexpr std::string_view UPDATE_TOPIC = "ARQ.RefData.Updated";

private:
	LiveRefDataUpdater( std::shared_ptr<Repository> repository, std::string_view msgSvcDSH )
		: m_repository( std::move( repository ) )
		, m_msgSvc( MessagingServiceFactory::inst().create( msgSvcDSH ) )
	{}

	void onMsg( Message&& msg );
	void processEntityUpdates();

private:
	std::shared_ptr<RD::Repository> m_repository;

	std::shared_ptr<IMessagingService> m_msgSvc;
	std::unique_ptr<ISubscription>     m_msgSub;

	std::thread       m_workerThread;
	std::atomic<bool> m_running = false;

	std::set<std::string_view> m_entitiesToUpdate;
	std::mutex                 m_entitiesToUpdateMutex;
	std::condition_variable    m_entitiesToUpdateCV;
};

class LiveRepository
{
public:
	explicit LiveRepository( std::shared_ptr<LiveRefDataUpdater> updater )
		: m_updater( std::move( updater ) )
	{
		if( !m_updater || !m_updater->repository() )
			throw ARQException( "LiveRepository requires an updater attached to a repository" );
	}

	void start() { m_updater->start(); }
	void stop()  { m_updater->stop(); }

	[[nodiscard]] const std::shared_ptr<Repository>& repository() const { return m_updater->repository(); }

	template<c_RefData T>
	[[nodiscard]] std::shared_ptr<Cache<T>> get() const
	{
		return repository()->get<T>();
	}

	template<c_RefData T>
	void reload()
	{
		repository()->reload<T>();
	}

private:
	std::shared_ptr<LiveRefDataUpdater> m_updater;
};

}
